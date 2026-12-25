package cli

import (
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

// Exercise a reference runner in memory. No policy, claim or effect is sent.
type observation struct {
	Policy                                    string
	Approved, Claimed, Healthy, Contradiction bool
	Native                                    ex.Phase
}

func (o observation) decision() string {
	switch o.Policy {
	case "NoChanges":
		if !o.Claimed && o.Native == ex.Succeeded && o.Healthy && !o.Contradiction {
			return "NoChanges"
		}
		return "Blocked"
	case "RequireApproval":
		if !o.Approved {
			return "Blocked"
		}
	case "Allow":
	default:
		return "Blocked"
	}
	kind, reason := "Failed", "ExecutionFailed"
	switch {
	case o.Native == ex.Cancelled:
		reason = "Cancelled"
	case o.Native == ex.Succeeded:
		if o.Claimed && o.Healthy && !o.Contradiction {
			kind, reason = "Ready", "Verified"
		} else {
			reason = "Blocked"
		}
	}
	_, reason, _ = ex.AfterClaim(o.Claimed, kind, reason, o.Native)
	return reason
}

func simulateCase(name string) ([]string, bool) {
	type trial struct {
		in   observation
		want string
	}
	ok := observation{Policy: "Allow", Native: ex.Succeeded, Claimed: true, Healthy: true}
	cases := map[string][]trial{
		"C06": {{observation{Policy: "Allow", Native: ex.Failed}, "ExecutionFailed"}, {observation{Policy: "Allow", Claimed: true, Native: ex.Failed}, "OutcomeUncertain"}, {ok, "Verified"}},
		"C08": {{ok, "Verified"}, {observation{Policy: "Deny"}, "Blocked"}, {observation{Policy: "RequireApproval"}, "Blocked"}, {observation{Policy: "RequireApproval", Approved: true, Native: ex.Succeeded, Claimed: true, Healthy: true}, "Verified"}, {observation{Policy: "NoChanges", Native: ex.Succeeded, Healthy: true}, "NoChanges"}, {observation{}, "Blocked"}, {observation{Policy: "Allow", Native: ex.Succeeded, Healthy: true}, "Blocked"}},
		"C14": {{observation{Policy: "Allow", Native: ex.Succeeded, Claimed: true}, "OutcomeUncertain"}, {observation{Policy: "Allow", Native: ex.Succeeded, Claimed: true, Healthy: true, Contradiction: true}, "OutcomeUncertain"}, {observation{Policy: "Allow", Native: ex.Failed}, "ExecutionFailed"}, {ok, "Verified"}},
		"C19": {{observation{Policy: "Allow", Native: ex.Cancelled}, "Cancelled"}, {observation{Policy: "Allow", Native: ex.Cancelled, Claimed: true}, "OutcomeUncertain"}, {observation{Policy: "Allow", Claimed: true}, "OutcomeUncertain"}},
	}
	var results []string
	for _, t := range cases[name] {
		got := t.in.decision()
		results = append(results, got)
		if got != t.want {
			return results, false
		}
	}
	return results, len(results) > 0
}

// Only validate literal edges. Native expression evaluation requires the engine.
func graph(spec ex.Data, engine string) bool {
	names := map[string]bool{}
	edges := map[string][]string{}
	var add func(any, bool) bool
	add = func(raw any, final bool) bool {
		items, ok := raw.([]any)
		if raw != nil && !ok {
			return false
		}
		for _, v := range items {
			t, _ := v.(ex.Data)
			n, _ := t["name"].(string)
			if n == "" || names[n] {
				return false
			}
			names[n] = true
			if engine == "tekton" {
				after, ok := t["runAfter"].([]any)
				if t["runAfter"] != nil && (!ok || final) {
					return false
				}
				for _, d := range after {
					a, _ := d.(string)
					edges[n] = append(edges[n], a)
				}
				continue
			}
			collect := func(raw any) bool {
				tasks, ok := raw.([]any)
				if !ok {
					return false
				}
				for _, task := range tasks {
					data, _ := task.(ex.Data)
					ref, _ := data["template"].(string)
					if ref == "" && data["inline"] != nil {
						continue
					}
					edges[n] = append(edges[n], ref)
				}
				return true
			}
			if d, ok := t["dag"].(ex.Data); ok && !collect(d["tasks"]) {
				return false
			}
			if steps, ok := t["steps"].([]any); ok {
				for _, group := range steps {
					if !collect(group) {
						return false
					}
				}
			}
		}
		return true
	}
	if engine == "tekton" {
		if !add(spec["tasks"], false) {
			return false
		}
		for _, v := range edges {
			for _, n := range v {
				if !names[n] {
					return false
				}
			}
		}
		if !add(spec["finally"], true) {
			return false
		}
	} else if !add(spec["templates"], false) {
		return false
	}
	visiting, seen := map[string]bool{}, map[string]bool{}
	var visit func(string) bool
	visit = func(n string) bool {
		if !names[n] || visiting[n] {
			return false
		}
		if seen[n] {
			return true
		}
		visiting[n] = true
		for _, next := range edges[n] {
			if !visit(next) {
				return false
			}
		}
		visiting[n] = false
		seen[n] = true
		return true
	}
	for n := range names {
		if !visit(n) {
			return false
		}
	}
	return true
}
