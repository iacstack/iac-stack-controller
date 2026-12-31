package controller

import (
	"context"
	"fmt"
	"sort"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type CheckProfile struct {
	Image      string `json:"image"`
	Account    string `json:"serviceAccountName"`
	AccountUID string `json:"serviceAccountUID"`
	Executor   string `json:"executorServiceAccountName,omitempty"`
}

func (p CheckProfile) validate(w NamedWorkflow) error {
	if !imageDigest.MatchString(p.Image) || !ex.ValidOpaque(p.AccountUID) || validName("check service account", p.Account, false) != nil || p.Account == w.ServiceAccountName || w.UsesStackNamespace() {
		return fmt.Errorf("check requires a fixed namespace, digest-pinned image and dedicated service account UID")
	}
	if w.Engine == "tekton" {
		if p.Executor != "" {
			return fmt.Errorf("Tekton check does not use an Argo executor")
		}
	} else if validName("check executor", p.Executor, false) != nil || p.Executor == p.Account || p.Executor == w.ServiceAccountName {
		return fmt.Errorf("isolated Argo executor required")
	}
	return nil
}

func (r *Reconciler) capabilities(alias string, engine ex.Engine, intent M, stack *unstructured.Unstructured) M {
	snap := engine.Snapshot()
	protocol := "LegacyPatch"
	if !authorizationRequired(snap) {
		protocol = "Disabled"
	} else if yes(snap["controllerClaim"]) {
		protocol = "ControllerClaimV1"
	}
	profile, ok := r.checkProfile(alias, engine)
	caps := M{"version": "v1", "alias": alias, "engine": fallback(str(snap["engine"]), "argo"), "claimProtocol": protocol, "check": ok, "retry": authorizationRequired(snap), "reviewDigest": yes(snap["reviewDigest"]), "generation": intent["generation"], "intentHash": intentDigest(intent), "integrationHash": intentDigest([]any{snap, profile})}
	if resolved := obj(obj(stack.Object["status"])["resolvedSource"]); len(resolved) > 0 {
		caps["resolutionHash"] = intentDigest(resolved)
	}
	if snap["engine"] != "tekton" {
		caps["managedApproval"] = snap["approvalRequest"] != nil
	} else if yes(snap["reviewDigest"]) {
		caps["managedApproval"] = true
	}
	return caps
}

// Store this evidence in the same stack CAS as Verified. Only a change
// relative to an established baseline on the same binding is an event.
func recordOutputEvidence(o *unstructured.Unstructured, run M, w *ex.Run, values M) {
	if w == nil || w.Result == nil || w.Result.Outcome != ex.Verified || !w.Result.Outputs.ValidFor(w.UID) || w.Resolution == nil || w.UID != run["workflowUID"] {
		return
	}
	old := obj(obj(o.Object["status"])["outputEvidence"])
	digest := w.Result.Outputs.SHA256
	scope := intentDigest([]any{string(o.GetUID()), w.Resolution.Binding, run["workflowRef"], run["integration"]})
	evidence := M{"version": "v1", "sha256": digest, "scope": scope, "workflowUID": w.UID, "sequence": run["sequence"]}
	if old["scope"] == scope && old["version"] == "v1" && old["sha256"] != digest && str(old["sha256"]) != "" {
		evidence["changed"] = true
		evidence["dispatchPending"] = true
	}
	values["outputEvidence"] = evidence
}
func sourceEvent(o *unstructured.Unstructured) M {
	status := obj(o.Object["status"])
	run := obj(status["execution"])
	ev := obj(status["outputEvidence"])
	d, err := Intent(o)
	matches := equal(run["intent"], d)
	if len(obj(d["inputRefs"])) > 0 || d["executionData"] != nil || obj(run["intent"])["executionData"] != nil {
		matches = sameDefinition(o, d, run)
	}
	if err != nil || !matches || !conditionTrue(o, "Ready") || yes(obj(o.Object["spec"])["suspend"]) || !o.GetDeletionTimestamp().IsZero() || run["closure"] != "Confirmed" || run["reason"] != "Verified" || !yes(ev["changed"]) || ev["workflowUID"] != run["workflowUID"] || ev["sequence"] != run["sequence"] {
		return nil
	}
	return M{"name": o.GetName(), "uid": string(o.GetUID()), "generation": o.GetGeneration(), "revisionAnnotation": o.GetAnnotations()[revision], "intentHash": run["intentHash"], "workflowUID": run["workflowUID"], "workflow": run["workflow"], "sequence": run["sequence"], "version": ev["version"], "sha256": ev["sha256"]}
}

func subscribed(o *unstructured.Unstructured, parent string) bool {
	s, err := specOf(o)
	if err != nil {
		return false
	}
	for _, d := range s.DependsOn {
		if d.Name == parent && d.CheckOnOutputChange {
			return true
		}
	}
	return false
}

func checkSpec(o *unstructured.Unstructured, caps, event M) M {
	spec := M{"operation": "Check", "stackRef": M{"name": o.GetName(), "uid": string(o.GetUID()), "generation": o.GetGeneration(), "revisionAnnotation": o.GetAnnotations()[revision]}, "intentHash": caps["intentHash"], "alias": caps["alias"], "integrationHash": caps["integrationHash"]}
	if caps["resolutionHash"] != nil {
		spec["resolutionHash"] = caps["resolutionHash"]
	}
	if len(event) > 0 {
		spec["upstream"] = event
	}
	return spec
}
func eventName(source M, targetUID string) string {
	return "impact-" + intentDigest([]any{source, targetUID})
}

// At most eight creates per reconciliation. The cursor only advances
// after create or verified readback, and survives leader changes.
func (r *Reconciler) dispatch(ctx context.Context, o *unstructured.Unstructured, ev M) error {
	source := sourceEvent(o)
	if source == nil {
		delete(ev, "dispatchPending")
		ev["dispatchReason"] = "StaleSource"
		return nil
	}
	all := stackList()
	if err := r.listFor(ctx, "output_dependents", all, client.InNamespace(o.GetNamespace())); err != nil {
		return err
	}
	sort.Slice(all.Items, func(i, j int) bool { return all.Items[i].GetName() < all.Items[j].GetName() })
	count := 0
	for i := range all.Items {
		target := &all.Items[i]
		if target.GetName() <= str(ev["after"]) || target.GetUID() == o.GetUID() || !subscribed(target, o.GetName()) {
			continue
		}
		if count >= 8 {
			return nil
		}
		d, err := Intent(target)
		alias, eng, lookup := r.resolveStackEngine(ctx, stackReference(target), target.GetNamespace())
		caps := M{"alias": alias, "integrationHash": intentDigest(nil), "intentHash": intentDigest(d)}
		if err == nil && lookup == nil {
			caps = r.capabilities(alias, eng, d, target)
		}
		q := checkObject()
		q.SetName(eventName(source, string(target.GetUID())))
		q.SetNamespace(o.GetNamespace())
		q.Object["spec"] = checkSpec(target, caps, source)
		if err = r.Create(ctx, q); apierrors.IsAlreadyExists(err) {
			stored := checkObject()
			if err = r.Reader.Get(ctx, client.ObjectKeyFromObject(q), stored); err != nil {
				return err
			}
			prev := obj(stored.Object["spec"])
			if !equal(prev, q.Object["spec"]) {
				ev["dispatchReason"] = "EventConflict"
			}
		} else if err != nil {
			return err
		}
		ev["after"] = target.GetName()
		count++
	}
	delete(ev, "after")
	delete(ev, "dispatchPending")
	return nil
}

// A check has its own reservation, never a replacement of the normal
// execution, the application claim or the coalescing request slot.
func (r *Reconciler) reconcileCheckState(ctx context.Context, o *unstructured.Unstructured, status, run, d M, alias string, engine ex.Engine, lookup, intentErr error) (bool, ctrl.Result, error) {
	var caps M
	if lookup == nil && intentErr == nil {
		caps = r.capabilities(alias, engine, d, o)
	}
	next := copyMap(status)
	dirty := false
	if !equal(status["capabilities"], any(caps)) && !(len(caps) == 0 && status["capabilities"] == nil) {
		if status["driftObservation"] != nil {
			next["driftObservation"] = reduceDrift(o, "Check", "", "Unknown", "", "", r.clock())
		}
		if len(caps) > 0 {
			next["capabilities"] = caps
		} else {
			delete(next, "capabilities")
		}
		dirty = true
	}
	ev := obj(next["outputEvidence"])
	distribute := r.dispatch
	if r.Platform.OutputContracts.Enabled {
		distribute = r.distribute
		if v2 := obj(next["outputContractV2"]); yes(v2["dispatchPending"]) {
			delete(ev, "dispatchPending")
			ev = v2
		}
		var profile CheckProfile
		if lookup == nil {
			profile, _ = r.checkProfile(alias, engine)
		}
		view := r.impactView(ctx, o, profile, caps)
		if len(view) > 0 {
			candidate := o.DeepCopy()
			obj(candidate.Object["status"])["dependencyImpactV2"] = view
			if capacity(candidate, true) != "" {
				view = nil
			}
		}
		if !equal(view, status["dependencyImpactV2"]) && !(len(view) == 0 && status["dependencyImpactV2"] == nil) {
			if len(view) > 0 {
				next["dependencyImpactV2"] = view
			} else {
				delete(next, "dependencyImpactV2")
			}
			dirty = true
		}
	}
	if yes(ev["dispatchPending"]) {
		if lookup != nil || intentErr != nil || !equal(run["integration"], engine.Snapshot()) || run["workflowRef"] != alias {
			delete(ev, "dispatchPending")
			ev["dispatchReason"] = "StaleSource"
		} else if err := distribute(ctx, o, ev); err != nil {
			return true, ctrl.Result{}, err
		}
		dirty = true
	}
	if dirty {
		o.Object["status"] = next
		return true, ctrl.Result{Requeue: true}, r.saveStatus(ctx, o)
	}
	reservation := obj(status["check"])
	if reservation["phase"] == "Reserved" {
		q := checkObject()
		err := r.Reader.Get(ctx, client.ObjectKey{Namespace: o.GetNamespace(), Name: str(reservation["name"])}, q)
		if err != nil && !apierrors.IsNotFound(err) {
			return true, ctrl.Result{}, err
		}
		if err == nil && string(q.GetUID()) == reservation["uid"] {
			result := obj(q.Object["status"])
			if !requestTerminal(str(result["phase"])) {
				return true, ctrl.Result{RequeueAfter: 10 * time.Second}, nil
			}
			for _, k := range []string{"phase", "reason", "closure", "workflowUID", "finishedAt", "workflow"} {
				if result[k] != nil {
					obj(next["check"])[k] = result[k]
				}
			}
		} else {
			obj(next["check"])["phase"] = "Blocked"
			obj(next["check"])["reason"] = "CheckRequestMissing"
			obj(next["check"])["closure"] = "Unknown"
		}
		r.completeScheduledCheck(o, next, run, caps, q)
		r.observeCheck(o, q, next, run, caps)
		o.Object["status"] = next
		err = r.saveStatus(ctx, o)
		if err == nil {
			r.checkCommitted(ctx, o, obj(next["check"]))
		}
		return true, ctrl.Result{Requeue: true}, err
	}
	return false, ctrl.Result{}, nil
}
