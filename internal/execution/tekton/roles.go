package tekton

import (
	"strings"

	"k8s.io/apimachinery/pkg/util/validation"
)

const roleParam = "iacstack-contract-role"

// roles indexes evidence producers, not graph edges. An empty role identifies
// an auxiliary task in the pinned spec. It can never stand in for a producer.
type roles struct {
	explicit bool
	byName   map[string]string
	byRole   map[string]string
}

func taskParams(v any) (M, bool) {
	out := M{}
	for _, entry := range arr(v) {
		p := obj(entry)
		key := str(p["name"])
		if _, duplicate := out[key]; duplicate || key == "" || p["value"] == nil {
			return nil, false
		}
		out[key] = p["value"]
	}
	return out, true
}

func hasMarker(task M) bool {
	for _, v := range arr(task["params"]) {
		if obj(v)["name"] == roleParam {
			return true
		}
	}
	return false
}

func retries(v M) bool {
	return v["retries"] != nil && wire(v["retries"]) != "0" || v["onError"] == "continue"
}

// resolveRoles only accepts literal declarations in the admitted Pipeline
// spec. Neither a run parameter nor a child's label can select a role.
func resolveRoles(s M) (roles, bool) {
	var r roles
	tasks, final := arr(s["tasks"]), arr(s["finally"])
	for _, group := range [][]any{tasks, final} {
		for _, v := range group {
			if hasMarker(obj(v)) {
				r.explicit = true
			}
		}
	}
	if !r.explicit {
		if !legacyPipeline(s) {
			return r, false
		}
	} else {
		spaces := arr(s["workspaces"])
		if len(spaces) > 1 || len(spaces) == 1 && obj(spaces[0])["name"] != "work" {
			return r, false
		}
		if !declares(s, "intent") {
			return r, false
		}
		for _, v := range arr(s["params"]) {
			if obj(v)["name"] == roleParam {
				return r, false
			}
		}
	}
	r.byName = map[string]string{}
	r.byRole = map[string]string{}
	for i, group := range [][]any{tasks, final} {
		for _, v := range group {
			t := obj(v)
			name := str(t["name"])
			if _, dup := r.byName[name]; dup || len(validation.IsDNS1123Label(name)) != 0 {
				return r, false
			}
			role := name
			if r.explicit {
				role = ""
				if hasMarker(t) {
					p, ok := taskParams(t["params"])
					if !ok || i != 0 {
						return r, false
					}
					role = strings.TrimPrefix(str(p[roleParam]), "v1.")
					if p[roleParam] != "v1."+role || !producer(t, role, p) {
						return r, false
					}
				} else if custom(obj(t["taskRef"])) {
					// A second IaCStack gate cannot be an auxiliary task.
					return r, false
				}
			}
			if role != "" {
				if r.byRole[role] != "" {
					return r, false
				}
				r.byRole[role] = name
			}
			r.byName[name] = role
		}
	}
	return r, r.byRole["plan"] != "" && (r.byRole["approval"] == "" || r.byRole["apply"] != "")
}

func declares(spec M, names ...string) bool {
	declared := map[string]bool{}
	for _, v := range arr(spec["params"]) {
		p := obj(v)
		name := str(p["name"])
		if _, dup := declared[name]; dup || name == "" {
			return false
		}
		declared[name] = p["type"] == nil || p["type"] == "string"
	}
	for _, name := range names {
		if !declared[name] {
			return false
		}
	}
	return true
}

func producer(t M, role string, p M) bool {
	if retries(t) || t["matrix"] != nil {
		return false
	}
	var required []string
	switch role {
	case "approval":
		return custom(obj(t["taskRef"])) && t["taskSpec"] == nil && len(p) == 2 && str(p["plan-id"]) != "" && validTimeout(t)
	case "plan":
		required = []string{"signal", "decision", "plan-id"}
	case "apply":
		if str(p["plan-id"]) == "" {
			return false
		}
		required = []string{"result"}
	default:
		return false
	}
	if t["taskRef"] != nil || p["intent"] != "$(params.intent)" || p["uid"] != "$(context.pipelineRun.uid)" {
		return false
	}
	spec := obj(t["taskSpec"])
	if len(arr(spec["steps"])) == 0 {
		return false
	}
	for _, v := range arr(spec["steps"]) {
		step := obj(v)
		if step["ref"] != nil || retries(step) {
			return false
		}
	}
	if !declares(spec, roleParam, "intent", "uid") || role == "apply" && !declares(spec, "plan-id") {
		return false
	}
	outputs := map[string]bool{}
	for _, v := range arr(spec["results"]) {
		result := obj(v)
		name := str(result["name"])
		if _, dup := outputs[name]; dup || name == "" {
			return false
		}
		outputs[name] = result["type"] == nil || result["type"] == "string"
	}
	for _, key := range required {
		if !outputs[key] {
			return false
		}
	}
	return true
}

func safePipeline(s M) bool { _, ok := resolveRoles(s); return ok }

func pipelineRoles(pr *Object) (roles, bool) {
	return resolveRoles(obj(obj(pr.Object["spec"])["pipelineSpec"]))
}

// EvidenceTaskNames returns the canonical role -> admitted PipelineTask name.
// Callers must first verify the parent and digest against the saved binding.
func EvidenceTaskNames(pr *Object) (map[string]string, bool) {
	r, ok := pipelineRoles(pr)
	return r.byRole, ok
}

func validProducerChild(spec M, role string, pr *Object) bool {
	p, ok := taskParams(spec["params"])
	if !ok || p[roleParam] != "v1."+role || retries(spec) {
		return false
	}
	if role == "approval" {
		return len(p) == 2 && custom(obj(spec["customRef"])) && spec["customSpec"] == nil && validTimeout(spec)
	}
	parent, ok := taskParams(obj(pr.Object["spec"])["params"])
	return ok && str(parent["intent"]) != "" && p["intent"] == parent["intent"] && p["uid"] == string(pr.GetUID()) && spec["taskRef"] == nil
}

// LegacyMain permits a retained v0.6 TaskRun without status.steps to use
// step-main only when the frozen definition uniquely identifies it.
func LegacyMain(pr *Object, role string) bool {
	r, ok := pipelineRoles(pr)
	if !ok || r.explicit || (role != "plan" && role != "apply") {
		return false
	}
	for _, v := range arr(obj(obj(pr.Object["spec"])["pipelineSpec"])["tasks"]) {
		t := obj(v)
		if t["name"] == role {
			steps := arr(obj(t["taskSpec"])["steps"])
			return len(steps) == 1 && obj(steps[0])["name"] == "main"
		}
	}
	return false
}
