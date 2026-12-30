package controller

import (
	"context"
	"slices"
	"sort"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func publicType(v any) string {
	switch v.(type) {
	case bool:
		return "boolean"
	case string:
		return "string"
	case []any:
		return "array"
	case M:
		return "object"
	case int64, float64:
		return "number"
	}
	return ""
}

// Only use the projection validated by recordPublicOutputs in this terminal CAS.
// V1 and V2 have independent baselines, even for the same publication.
func (r *Reconciler) recordContract(o *unstructured.Unstructured, run, values M, w *ex.Run, kind, reason string) {
	if !r.Platform.OutputContracts.Enabled {
		return
	}
	if kind == "Destroyed" && reason == "Verified" && closure(run, reason) == "Confirmed" {
		values["outputContractV2"] = nil
		return
	}
	if kind != "Ready" || reason != "Verified" || w == nil || w.Resolution == nil || w.Resolution.Binding == "" || onDemand(o) {
		return
	}
	pub := obj(values["outputPublication"])
	old := obj(obj(o.Object["status"])["outputContractV2"])
	if pub["state"] != "Fresh" || pub["sequence"] != run["sequence"] || pub["workflowUID"] != w.UID || pub["uid"] != string(o.GetUID()) {
		if len(old) > 0 {
			stale := copyMap(old)
			stale["freshness"] = "Unavailable"
			stale["gap"] = true
			delete(stale, "dispatchPending")
			values["outputContractV2"] = stale
		}
		return
	}
	selected := obj(values["outputs"])
	keys := make([]string, 0, len(selected))
	for k := range selected {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	scope := intentDigest([]any{"iacstack.io/output-scope/v2", pub["uid"], w.Resolution.Binding, run["workflowRef"], run["integration"], keys})
	contract := fields(pub, "generation", "sequence", "workflowUID", "intentHash", "observedAt", "definitionDigest")
	contract["schema"] = "iacstack.io/outputs/v2"
	contract["producerUID"] = pub["uid"]
	contract["scopeDigest"] = scope
	contract["revision"] = intentDigest(pub["revision"])
	ref := w.Resolution.Reference
	if !commitPattern.MatchString(ref) {
		ref = "sha256:" + intentDigest(ref)
	}
	contract["resolvedRevision"] = ref
	contract["freshness"] = "Fresh"
	prev := map[string]M{}
	if old["scopeDigest"] == scope && old["producerUID"] == pub["uid"] {
		for _, it := range arr(old["entries"]) {
			prev[str(obj(it)["key"])] = obj(it)
		}
		if yes(old["gap"]) {
			contract["coverageGap"] = true
		}
	}
	comparable := len(prev) == len(keys)
	comparison := "Baseline"
	if comparable {
		comparison = "Unchanged"
	}
	var entries, pairs []any
	for _, k := range keys {
		v := selected[k]
		typ := publicType(v)
		if typ == "" {
			return
		}
		if f, ok := v.(float64); ok && f == 0 {
			v = int64(0)
		}
		fingerprint := intentDigest([]any{"iacstack.io/output-key/v2", scope, k, typ, v})
		prior := prev[k]
		change := "Baseline"
		if comparable {
			change = "Unchanged"
			if prior["type"] != typ {
				change = "TypeChanged"
			} else if prior["fingerprint"] != fingerprint {
				change = "Changed"
			}
			if change != "Unchanged" {
				comparison = "Changed"
			}
		}
		entries = append(entries, M{"key": k, "type": typ, "fingerprint": fingerprint, "change": change})
		pairs = append(pairs, []any{k, prior["fingerprint"], fingerprint})
	}
	contract["comparison"], contract["entries"] = comparison, entries
	contract["eventDigest"] = intentDigest([]any{scope, pub["uid"], run["sequence"], w.UID, ref, pairs})
	if comparison == "Changed" {
		contract["dispatchPending"] = true
	}
	if len(entries) > 32 || len(canonical(contract)) > projectionLimit {
		contract = M{"schema": "iacstack.io/outputs/v2", "producerUID": pub["uid"], "freshness": "Unavailable", "gap": true, "reason": "OutputContractTooLarge"}
	}
	values["outputContractV2"] = contract
}

func projectContract(o *unstructured.Unstructured, status M) {
	ev := obj(status["outputContractV2"])
	if len(ev) == 0 {
		return
	}
	if ev["freshness"] == "Unavailable" && ev["reason"] == "OutputContractTooLarge" && ev["producerUID"] == string(o.GetUID()) {
		return
	}
	s, e := specOf(o)
	if e != nil || ev["producerUID"] != string(o.GetUID()) || len(s.Outputs) != len(arr(ev["entries"])) {
		delete(status, "outputContractV2")
		return
	}
	for _, item := range arr(ev["entries"]) {
		if !slices.Contains(s.Outputs, str(obj(item)["key"])) {
			delete(status, "outputContractV2")
			return
		}
	}
	if obj(status["outputPublication"])["state"] != "Fresh" || obj(status["execution"])["sequence"] != ev["sequence"] {
		if ev["freshness"] != "Unavailable" {
			ev["freshness"] = "Stale"
		}
		if attemptEnd(obj(status["execution"])) != "" && obj(status["execution"])["reason"] != "NoChanges" {
			ev["gap"] = true
		}
		delete(ev, "dispatchPending")
	}
}

func currentContract(parent *unstructured.Unstructured) (M, M) {
	status := obj(parent.Object["status"])
	run := obj(status["execution"])
	ev := obj(status["outputContractV2"])
	if len(ev) == 0 || ev["producerUID"] != string(parent.GetUID()) || ev["freshness"] != "Fresh" || ev["workflowUID"] != run["workflowUID"] || ev["sequence"] != run["sequence"] || ev["intentHash"] != run["intentHash"] || ev["revision"] != intentDigest(parent.GetAnnotations()[revision]) || onDemand(parent) {
		return nil, nil
	}
	projection := parent.DeepCopy()
	obj(projection.Object["status"])["outputEvidence"] = M{"changed": true, "version": "v2", "sha256": ev["eventDigest"], "sequence": ev["sequence"], "workflowUID": ev["workflowUID"]}
	source := sourceEvent(projection)
	if source == nil {
		return nil, nil
	}
	if ev["comparison"] != "Changed" {
		source = nil
	}
	return ev, source
}

// evaluateEdge is shared by delivery, admission of a Check and impact readback.
// A complete, comparable filter is authoritative even if the V1 digest changed.
func evaluateEdge(parent, target *unstructured.Unstructured, supported bool) (M, M) {
	info := M{"sourceName": parent.GetName(), "sourceUID": string(parent.GetUID()), "targetUID": string(target.GetUID()), "targetGeneration": target.GetGeneration(), "assessment": "NotSubscribed", "checkState": "NotRequested", "changedKeys": []any{}}
	s, err := specOf(target)
	if err != nil || !subscribed(target, parent.GetName()) {
		return info, nil
	}
	var keys []string
	for _, d := range s.DependsOn {
		if d.Name == parent.GetName() {
			keys = d.CheckOutputKeys
		}
	}
	v1 := sourceEvent(parent)
	ev, v2 := currentContract(parent)
	info["assessment"] = "Unknown"
	info["reason"] = "BroadSubscription"
	if len(ev) > 0 {
		info["sourceSequence"] = ev["sequence"]
		info["sourceRevision"] = ev["revision"]
		info["eventDigest"] = ev["eventDigest"]
		info["observedAt"] = ev["observedAt"]
	}
	if len(keys) == 0 {
		return info, v1
	}
	if ev == nil {
		info["reason"] = "Unavailable"
		if obj(obj(parent.Object["status"])["outputContractV2"])["freshness"] == "Stale" {
			info["assessment"] = "Stale"
		}
		return info, v1
	}
	if ev["comparison"] == "Baseline" {
		info["assessment"] = "Baseline"
		info["reason"] = "Baseline"
		return info, v1
	}
	verdict := "Unchanged"
	changes := []any{}
	seen := 0
	for _, it := range arr(ev["entries"]) {
		k := str(obj(it)["key"])
		if !slices.Contains(keys, k) {
			continue
		}
		seen++
		switch obj(it)["change"] {
		case "TypeChanged":
			verdict = "TypeChanged"
		case "Changed":
			if verdict != "TypeChanged" {
				verdict = "Affected"
			}
		case "Unchanged":
			continue
		default:
			return info, v1
		}
		changes = append(changes, k)
	}
	if seen != len(keys) {
		info["reason"] = "Absent"
		return info, v1
	}
	info["assessment"], info["reason"], info["changedKeys"] = verdict, "Compared", changes
	if len(changes) == 0 {
		return info, nil
	}
	if !supported {
		info["assessment"] = "UnsupportedProfile"
		info["reason"] = "UnsupportedProfile"
		return info, v1
	}
	return info, v2
}

func (r *Reconciler) v2Profile(p CheckProfile) bool {
	return r.Platform.OutputContracts.Enabled && slices.Contains(r.Platform.OutputContracts.CheckerImages, p.Image)
}
func (r *Reconciler) selectedEvent(parent, target *unstructured.Unstructured, p CheckProfile) M {
	if !r.Platform.OutputContracts.Enabled {
		return sourceEvent(parent)
	}
	_, event := evaluateEdge(parent, target, r.v2Profile(p))
	return event
}

func (r *Reconciler) impactView(ctx context.Context, target *unstructured.Unstructured, profile CheckProfile, caps M) M {
	s, e := specOf(target)
	if e != nil || len(s.DependsOn) == 0 {
		return nil
	}
	sort.Slice(s.DependsOn, func(i, j int) bool { return s.DependsOn[i].Name < s.DependsOn[j].Name })
	view := M{"schema": "iacstack.io/impact/v2", "items": []any{}}
	for _, edge := range s.DependsOn {
		if len(arr(view["items"])) == 32 {
			view["partial"] = true
			break
		}
		parent := stackObject()
		row := M{"sourceName": edge.Name, "assessment": "Unknown", "reason": "Unavailable", "targetUID": string(target.GetUID()), "targetGeneration": target.GetGeneration(), "checkState": "Unknown"}
		if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: target.GetNamespace(), Name: edge.Name}, parent); err == nil {
			var event M
			row, event = evaluateEdge(parent, target, r.v2Profile(profile))
			if event != nil {
				row["sourceSequence"] = event["sequence"]
				row["eventDigest"] = event["sha256"]
				q := checkObject()
				err := r.Reader.Get(ctx, client.ObjectKey{Namespace: target.GetNamespace(), Name: eventName(event, string(target.GetUID()))}, q)
				if err == nil && equal(q.Object["spec"], checkSpec(target, caps, event)) {
					row["checkState"] = fallback(str(obj(q.Object["status"])["phase"]), "Requested")
					row["checkRef"] = M{"name": q.GetName(), "uid": string(q.GetUID())}
				} else if !apierrors.IsNotFound(err) {
					row["checkState"] = "Unknown"
				}
			}
		} else {
			view["partial"] = true
		}
		previous := arr(view["items"])
		view["items"] = append(previous, row)
		if len(canonical(view)) > projectionLimit {
			view["items"] = previous
			view["partial"] = true
			break
		}
	}
	if yes(view["partial"]) {
		for rows := arr(view["items"]); len(rows) > 0 && len(canonical(view)) > projectionLimit; {
			rows = rows[:len(rows)-1]
			view["items"] = rows
		}
	}
	return view
}

// Two producer status commits precede CREATE. Once delivery may have started,
// recovery only reads the deterministic name. Never recreate an uncertain check.
func (r *Reconciler) distribute(ctx context.Context, parent *unstructured.Unstructured, cursor M) error {
	v1 := sourceEvent(parent)
	_, v2 := currentContract(parent)
	finish := func(reason string) error {
		delete(cursor, "delivery")
		delete(cursor, "dispatchPending")
		delete(cursor, "after")
		if reason != "" {
			cursor["dispatchReason"] = reason
		}
		return nil
	}
	if v1 == nil && v2 == nil {
		return finish("StaleSource")
	}
	reservation := obj(cursor["delivery"])
	var targets []unstructured.Unstructured
	if len(reservation) > 0 {
		target := stackObject()
		if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: parent.GetNamespace(), Name: str(reservation["target"])}, target); err != nil {
			if !apierrors.IsNotFound(err) {
				return err
			}
			cursor["after"] = reservation["target"]
			delete(cursor, "delivery")
			cursor["dispatchReason"] = "StaleTarget"
			return nil
		}
		targets = []unstructured.Unstructured{*target}
	} else {
		list := stackList()
		if err := r.listFor(ctx, "output_dependents", list, client.InNamespace(parent.GetNamespace())); err != nil {
			return err
		}
		targets = list.Items
		sort.Slice(targets, func(i, j int) bool { return targets[i].GetName() < targets[j].GetName() })
	}
	for i := range targets {
		t := &targets[i]
		uid := string(t.GetUID())
		if t.GetName() <= str(cursor["after"]) || uid == string(parent.GetUID()) {
			continue
		}
		advance := func(reason string) error {
			cursor["after"] = t.GetName()
			delete(cursor, "delivery")
			if reason != "" {
				cursor["dispatchReason"] = reason
			}
			return nil
		}
		if !subscribed(t, parent.GetName()) || !t.GetDeletionTimestamp().IsZero() || onDemand(t) || yes(obj(t.Object["spec"])["suspend"]) {
			if len(reservation) > 0 {
				return advance("StaleTarget")
			}
			continue
		}
		d, e := Intent(t)
		alias, eng, err := r.resolveStackEngine(ctx, stackReference(t), t.GetNamespace())
		if e != nil || err != nil || d["operation"] != "apply" {
			if len(reservation) > 0 {
				return advance("StaleTarget")
			}
			continue
		}
		profile, ok := r.checkProfile(alias, eng)
		selected := r.selectedEvent(parent, t, profile)
		if !ok || selected == nil {
			if len(reservation) > 0 {
				return advance("StaleTarget")
			}
			continue
		}
		name := eventName(selected, uid)
		caps := r.capabilities(alias, eng, d, t)
		spec := checkSpec(t, caps, selected)
		binding := M{"target": t.GetName(), "uid": uid, "generation": t.GetGeneration(), "name": name, "digest": intentDigest(spec)}
		if len(reservation) > 0 && !equal(binding, fields(reservation, "target", "uid", "generation", "name", "digest")) {
			return advance("StaleTarget")
		}
		for _, event := range []M{v1, v2} {
			if event == nil {
				continue
			}
			prior := checkObject()
			key := client.ObjectKey{Namespace: t.GetNamespace(), Name: eventName(event, uid)}
			if err := r.Reader.Get(ctx, key, prior); err == nil {
				if !equal(prior.Object["spec"], checkSpec(t, caps, event)) || prior.GetUID() == "" || key.Name != name {
					return advance("EventConflict")
				}
				if event["version"] == "v2" && obj(prior.Object["status"])["deliveryUID"] != string(prior.GetUID()) {
					if !yes(reservation["started"]) {
						return advance("EventConflict")
					}
					if err := r.confirmDelivery(ctx, prior); err != nil {
						return err
					}
				}
				return advance("")
			} else if !apierrors.IsNotFound(err) {
				return err
			}
		}
		if yes(reservation["started"]) {
			return advance("DeliveryUnknown")
		}
		if len(reservation) == 0 {
			candidate := parent.DeepCopy()
			key := "outputEvidence"
			if cursor["schema"] != nil {
				key = "outputContractV2"
			}
			bound := copyMap(cursor)
			bound["delivery"] = copyMap(binding)
			obj(bound["delivery"])["started"] = true
			obj(candidate.Object["status"])[key] = bound
			if err := r.beforeEffect(ctx, candidate); err != nil {
				return err
			}
			cursor["delivery"] = binding
			return nil
		}
		reservation["started"] = true
		next := parent.DeepCopy()
		snapshot := obj(next.Object["status"])
		key := "outputEvidence"
		if cursor["schema"] != nil {
			key = "outputContractV2"
		}
		snapshot[key] = copyMap(cursor)
		if key == "outputContractV2" {
			delete(obj(snapshot["outputEvidence"]), "dispatchPending")
		}
		if err := r.writeStatus(ctx, next, true, nil); err != nil {
			return err
		}
		parent.SetResourceVersion(next.GetResourceVersion())
		q := checkObject()
		q.SetNamespace(t.GetNamespace())
		q.SetName(name)
		q.Object["spec"] = spec
		if err := r.Create(ctx, q); err != nil && !apierrors.IsAlreadyExists(err) {
			return err
		}
		stored := checkObject()
		if err := r.Reader.Get(ctx, client.ObjectKeyFromObject(q), stored); err != nil {
			return err
		}
		if !equal(stored.Object["spec"], spec) || q.GetUID() != "" && stored.GetUID() != q.GetUID() {
			return advance("EventConflict")
		}
		if selected["version"] == "v2" {
			if err := r.confirmDelivery(ctx, stored); err != nil {
				return err
			}
		}
		return advance("")
	}
	return finish("")
}

// Admission of V2 checks also requires a producer-side delivery. An arbitrary
// caller with permission to submit manual checks cannot assert that receipt.
func (r *Reconciler) confirmDelivery(ctx context.Context, q *unstructured.Unstructured) error {
	if q.GetUID() == "" {
		return apierrors.NewBadRequest("missing request identity")
	}
	status := copyMap(obj(q.Object["status"]))
	status["deliveryUID"] = string(q.GetUID())
	return r.requestStatus(ctx, q, status)
}
