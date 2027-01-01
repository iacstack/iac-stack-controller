package controller

import (
	"context"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"slices"
	"sort"
	"strings"
	"time"

	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/wait"
	"k8s.io/client-go/util/workqueue"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	crcontroller "sigs.k8s.io/controller-runtime/pkg/controller"
	"sigs.k8s.io/controller-runtime/pkg/controller/controllerutil"
	"sigs.k8s.io/controller-runtime/pkg/handler"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

const protection = "iacstack.io/composition-protection"

type compositionController struct{ *Reconciler }

type compositionRetry struct {
	workqueue.TypedRateLimiter[ctrl.Request]
}

func (l compositionRetry) When(key ctrl.Request) time.Duration {
	return min(5*time.Minute, wait.Jitter(l.TypedRateLimiter.When(key), 0.2))
}

func CompositionObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackComposition"))
	return o
}
func (r *Reconciler) setupComposition(m ctrl.Manager) error {
	byParent := handler.EnqueueRequestsFromMapFunc(func(ctx context.Context, o client.Object) []reconcile.Request {
		a := o.GetAnnotations()
		if a[ownerPrefix+"uid"] == "" || a[ownerPrefix+"name"] == "" || !strings.HasPrefix(o.GetName(), "iacsc-") {
			return nil
		}
		return []reconcile.Request{{NamespacedName: client.ObjectKey{Namespace: o.GetNamespace(), Name: a[ownerPrefix+"name"]}}}
	})
	retry := compositionRetry{workqueue.NewTypedItemExponentialFailureRateLimiter[ctrl.Request](2*time.Second, 5*time.Minute)}
	return ctrl.NewControllerManagedBy(m).Named("iacstack-composition").
		For(CompositionObject()).Watches(stackObject(), byParent).
		WithOptions(crcontroller.Options{RateLimiter: retry}).
		Complete(compositionController{r})
}

func (c compositionController) reportParent(ctx context.Context, o *unstructured.Unstructured, status M, phase, reason, id string) (ctrl.Result, error) {
	old := obj(o.Object["status"])
	yesno := "False"
	if phase == "Ready" {
		yesno = "True"
	}
	if phase == "Partial" {
		yesno = "Unknown"
	}
	status["phase"], status["reason"], status["observedGeneration"] = phase, reason, o.GetGeneration()
	if reason == "Reserved" || reason == "Draining" || phase == "Teardown" || phase == "Destroyed" {
		delete(status, "counts")
	}
	actor := "Controller"
	switch phase {
	case "Blocked", "Failed", "Suspended", "DriftDetected", "WaitingForRequest":
		actor = "Operator"
	case "WaitingForApproval":
		actor = "Reviewer"
	}
	status["nextAction"] = M{"code": reason, "actor": actor}
	if id != "" {
		obj(status["nextAction"])["childID"] = id
	}
	cond := M{"type": "Ready", "status": yesno, "reason": reason, "observedGeneration": o.GetGeneration(), "lastTransitionTime": c.stamp()}
	for _, raw := range arr(old["conditions"]) {
		prev := obj(raw)
		if prev["type"] == "Ready" && prev["status"] == yesno && prev["lastTransitionTime"] != nil {
			cond["lastTransitionTime"] = prev["lastTransitionTime"]
		}
	}
	status["conditions"] = []any{cond}
	if !equal(status, old) {
		o.Object["status"] = status
		err := c.writeStatus(ctx, o, reason == "Reserved", old)
		if err == nil {
			compositionTransitions.WithLabelValues(phase, reason).Inc()
			ctrl.LoggerFrom(ctx).Info("Composition status committed", "event", "composition.status.updated", "version", "v1", "observedAt", c.stamp(), "uid", string(o.GetUID()), "generation", o.GetGeneration(), "phase", phase, "reason", reason, "nextActor", actor)
		}
		return ctrl.Result{RequeueAfter: time.Second}, err
	}
	switch reason {
	case "PinUnavailable", "CatalogMismatch", "AdmissionUnavailable", "UnsupportedProfile", "InvalidChild":
		return again(nil)
	}
	return ctrl.Result{RequeueAfter: 5 * time.Minute}, nil
}
func rowsByID(status M) map[string]M {
	rows := map[string]M{}
	for _, raw := range arr(status["children"]) {
		row := obj(raw)
		rows[str(row["id"])] = row
	}
	return rows
}
func marked(o, child *unstructured.Unstructured, row M) bool {
	a := child.GetAnnotations()
	id := str(row["id"])
	if child.GetName() != childName(o, id) || a[ownerPrefix+"name"] != o.GetName() || a[ownerPrefix+"uid"] != string(o.GetUID()) || a[ownerPrefix+"childID"] != id || child.GetUID() == "" || len(child.GetOwnerReferences()) != 0 || !child.GetDeletionTimestamp().IsZero() {
		return false
	}
	if a[ownerPrefix+"renderDigest"] == "" || a[ownerPrefix+"templateCommit"] == "" || a[ownerPrefix+"templateDigest"] == "" {
		return false
	}
	if row["uid"] != nil && row["uid"] != string(child.GetUID()) {
		return false
	}
	hash := childHash(obj(child.Object["spec"]))
	return hash == a[ownerPrefix+"specDigest"] && (hash == row["specDigest"] || hash == row["previousDigest"]) && (a[ownerPrefix+"renderDigest"] == row["renderDigest"] || a[ownerPrefix+"renderDigest"] == row["previousRender"])
}
func stampChild(parent, child *unstructured.Unstructured, plan *render, p *childPlan) {
	a := child.GetAnnotations()
	if a == nil {
		a = map[string]string{}
	}
	for key, v := range map[string]string{"name": parent.GetName(), "uid": string(parent.GetUID()), "childID": p.id, "templateVersion": plan.entry.Version, "templateDigest": plan.entry.Digest, "templateCommit": plan.commit, "renderDigest": plan.digest, "specDigest": p.hash} {
		a[ownerPrefix+key] = v
	}
	child.SetAnnotations(a)
}
func stagedChild(parent *unstructured.Unstructured, plan *render, p *childPlan) *unstructured.Unstructured {
	x := stackObject()
	x.SetNamespace(parent.GetNamespace())
	x.SetName(p.name)
	x.Object["spec"] = copyMap(p.spec)
	obj(x.Object["spec"])["suspend"] = true
	stampChild(parent, x, plan, p)
	return x
}
func pending(child *unstructured.Unstructured) bool {
	st := obj(child.Object["status"])
	run := obj(st["execution"])
	return len(run) > 0 && attemptEnd(run) == "" || obj(st["check"])["phase"] == "Reserved"
}
func (c compositionController) writeChild(ctx context.Context, parent, child *unstructured.Unstructured) (ctrl.Result, error) {
	fresh := CompositionObject()
	if err := c.Reader.Get(ctx, client.ObjectKeyFromObject(parent), fresh); err != nil {
		return done(err)
	}
	if parent.GetResourceVersion() != fresh.GetResourceVersion() || parent.GetUID() != fresh.GetUID() || !c.protected(ctx, fresh) {
		return again(nil)
	}
	if !yes(obj(child.Object["spec"])["suspend"]) || child.GetUID() == "" {
		if err := c.beforeEffect(ctx, fresh); err != nil {
			return done(err)
		}
		if err := c.beforeEffect(ctx, child); err != nil {
			return done(err)
		}
	}
	if child.GetUID() == "" {
		if !fresh.GetDeletionTimestamp().IsZero() {
			return again(nil)
		}
		return ctrl.Result{RequeueAfter: time.Second}, c.Create(ctx, child)
	}
	return ctrl.Result{RequeueAfter: time.Second}, c.Update(ctx, child)
}
func (c compositionController) Reconcile(ctx context.Context, req ctrl.Request) (ctrl.Result, error) {
	o := CompositionObject()
	if err := c.Reader.Get(ctx, req.NamespacedName, o); err != nil {
		return done(client.IgnoreNotFound(err))
	}
	if !c.Platform.Composition.Enabled || !c.watchesNamespace(req.Namespace) || o.GetUID() == "" {
		return done(nil)
	}
	status := copyMap(obj(o.Object["status"]))
	block := func(reason, id string) (ctrl.Result, error) {
		return c.reportParent(ctx, o, status, "Blocked", reason, id)
	}
	if len(o.GetOwnerReferences()) > 0 || !c.protected(ctx, o) {
		return block("AdmissionUnavailable", "")
	}
	deleting := !o.GetDeletionTimestamp().IsZero()
	if !controllerutil.ContainsFinalizer(o, protection) {
		if deleting {
			return done(nil)
		}
		controllerutil.AddFinalizer(o, protection)
		return again(c.Update(ctx, o))
	}
	rows := rowsByID(status)
	children := map[string]*unstructured.Unstructured{}
	for id, row := range rows {
		child := stackObject()
		err := c.Reader.Get(ctx, client.ObjectKey{Namespace: req.Namespace, Name: str(row["name"])}, child)
		if apierrors.IsNotFound(err) {
			if row["uid"] != nil {
				return block("OwnershipConflict", id)
			}
			continue
		}
		if err != nil {
			return done(err)
		}
		if !marked(o, child, row) {
			return block("OwnershipConflict", id)
		}
		children[id] = child
		if row["uid"] == nil {
			if !yes(obj(child.Object["spec"])["suspend"]) || yes(obj(obj(child.Object["spec"])["lifecycle"])["destroy"]) {
				return block("OwnershipConflict", id)
			}
			row["uid"] = string(child.GetUID())
			row["generation"] = child.GetGeneration()
			row["phase"] = "Staged"
			return c.reportParent(ctx, o, status, "Progressing", "Readback", id)
		}
	}
	if deleting {
		for id, x := range children {
			spec := obj(x.Object["spec"])
			if yes(obj(spec["lifecycle"])["destroy"]) && !destroyed(x) {
				return block("TeardownIncomplete", id)
			}
			if !yes(spec["suspend"]) && !destroyed(x) {
				spec["suspend"] = true
				return c.writeChild(ctx, o, x)
			}
			if pending(x) {
				return c.reportParent(ctx, o, status, "Suspended", "Draining", id)
			}
			a := x.GetAnnotations()
			if a[ownerPrefix+"retained"] != "true" {
				a[ownerPrefix+"retained"] = "true"
				x.SetAnnotations(a)
				return c.writeChild(ctx, o, x)
			}
		}
		controllerutil.RemoveFinalizer(o, protection)
		return done(c.Update(ctx, o))
	}
	plan, reason := c.render(ctx, o)
	if reason != "" {
		return block(reason, "")
	}
	spec := obj(o.Object["spec"])
	previous := obj(status["template"])
	if previous["version"] == plan.entry.Version && (previous["commit"] != plan.commit || previous["digest"] != plan.entry.Digest) {
		return block("VersionConflict", "")
	}
	if spec["teardown"] != nil {
		return c.teardown(ctx, o, plan, status, children)
	}
	if len(rows) > 0 && len(rows) != len(plan.order) {
		return block("MigrationRequired", "")
	}
	if status["renderDigest"] != plan.digest {
		var next []any
		ids := slices.Clone(plan.order)
		sort.Strings(ids)
		for _, id := range ids {
			p := plan.children[id]
			old := rows[id]
			if len(rows) > 0 && (old == nil || old["shapeDigest"] != p.shape) {
				return block("MigrationRequired", id)
			}
			row := M{"id": id, "name": p.name, "specDigest": p.hash, "shapeDigest": p.shape, "renderDigest": plan.digest, "phase": "Reserved", "parentGeneration": o.GetGeneration()}
			if x := children[id]; x != nil {
				row["uid"] = string(x.GetUID())
				row["previousDigest"] = childHash(obj(x.Object["spec"]))
				row["previousRender"] = x.GetAnnotations()[ownerPrefix+"renderDigest"]
				if yes(obj(obj(x.Object["spec"])["lifecycle"])["destroy"]) {
					return block("TeardownIncomplete", id)
				}
				probe := x.DeepCopy()
				probe.Object["spec"] = copyMap(p.spec)
				obj(probe.Object["spec"])["suspend"] = true
				stampChild(o, probe, plan, p)
				if err := c.Update(ctx, probe, client.DryRunAll, client.FieldValidation("Strict")); err != nil {
					return block("InvalidChild", id)
				}
			} else {
				if err := c.Reader.Get(ctx, client.ObjectKey{Namespace: req.Namespace, Name: p.name}, stackObject()); !apierrors.IsNotFound(err) {
					return block("OwnershipConflict", id)
				}
				if err := c.Create(ctx, stagedChild(o, plan, p), client.DryRunAll, client.FieldValidation("Strict")); err != nil {
					return block("InvalidChild", id)
				}
			}
			next = append(next, row)
		}
		status["children"], status["renderDigest"] = next, plan.digest
		status["template"] = M{"version": plan.entry.Version, "commit": plan.commit, "digest": plan.entry.Digest}
		return c.reportParent(ctx, o, status, "Progressing", "Reserved", "")
	}
	for _, id := range plan.order {
		if x := children[id]; x != nil && x.GetAnnotations()[ownerPrefix+"renderDigest"] == plan.digest {
			a := x.GetAnnotations()
			if a[ownerPrefix+"templateVersion"] != plan.entry.Version || a[ownerPrefix+"templateCommit"] != plan.commit || a[ownerPrefix+"templateDigest"] != plan.entry.Digest {
				return block("OwnershipConflict", id)
			}
		}
		if children[id] == nil {
			return c.writeChild(ctx, o, stagedChild(o, plan, plan.children[id]))
		}
	}
	// Drain every affected dependent before replacing the first changed spec.
	affected := map[string]bool{}
	for _, id := range plan.order {
		x, p := children[id], plan.children[id]
		affected[id] = childHash(obj(x.Object["spec"])) != p.hash
		for _, dep := range p.deps {
			affected[id] = affected[id] || affected[dep]
		}
		if yes(obj(obj(x.Object["spec"])["lifecycle"])["destroy"]) {
			return block("OwnershipConflict", id)
		}
	}
	for i := len(plan.order) - 1; i >= 0; i-- {
		id := plan.order[i]
		x := children[id]
		s := obj(x.Object["spec"])
		if !affected[id] && !yes(spec["suspend"]) && !yes(plan.children[id].spec["suspend"]) {
			continue
		}
		if !yes(s["suspend"]) {
			s["suspend"] = true
			return c.writeChild(ctx, o, x)
		}
		if pending(x) {
			return c.reportParent(ctx, o, status, "Progressing", "Draining", id)
		}
		if obj(obj(x.Object["status"])["execution"])["closure"] == "Unknown" {
			return block("OutcomeUncertain", id)
		}
	}
	for _, id := range plan.order {
		p, x := plan.children[id], children[id]
		if x.GetAnnotations()[ownerPrefix+"renderDigest"] != plan.digest {
			if childHash(obj(x.Object["spec"])) != p.hash {
				x.Object["spec"] = copyMap(p.spec)
				obj(x.Object["spec"])["suspend"] = true
			}
			stampChild(o, x, plan, p)
			return c.writeChild(ctx, o, x)
		}
	}
	for _, id := range plan.order {
		p, x := plan.children[id], children[id]
		suspend := yes(spec["suspend"]) || yes(p.spec["suspend"])
		if yes(obj(x.Object["spec"])["suspend"]) != suspend {
			obj(x.Object["spec"])["suspend"] = suspend
			return c.writeChild(ctx, o, x)
		}
	}
	return c.aggregate(ctx, o, plan, status, children)
}

func (c compositionController) aggregate(ctx context.Context, o *unstructured.Unstructured, plan *render, status M, children map[string]*unstructured.Unstructured) (ctrl.Result, error) {
	rows := rowsByID(status)
	priorities := []string{"Blocked", "Failed", "Suspended", "Partial", "WaitingForRequest", "WaitingForApproval", "DriftDetected", "Progressing", "Ready"}
	phase, reason, childID := "Ready", "Verified", ""
	counts := M{}
	for _, id := range plan.order {
		x := children[id]
		row := rows[id]
		st := obj(x.Object["status"])
		run := obj(st["execution"])
		state, why := "Progressing", "Reconciling"
		view := summary.Project(x, c.clock())
		observed := x.GetGeneration() > 0 && num(st["observedGeneration"]) == x.GetGeneration() && x.GetUID() != "" && row["uid"] == string(x.GetUID())
		switch {
		case yes(obj(x.Object["spec"])["suspend"]):
			state, why = "Suspended", "Suspended"
		case !observed:
			state, why = "Partial", "Stale"
		case conditionTrue(x, "Failed"):
			state, why = "Failed", "ChildFailed"
		case conditionTrue(x, "ReconcileBlocked"):
			state, why = "Blocked", "ChildBlocked"
		case view["approval"] == "Pending" && view["nextAction"] == "Review plan":
			state, why = "WaitingForApproval", "ReviewRequired"
		case view["approval"] == "Invalid" || view["approval"] == "Decision changed":
			state, why = "Blocked", "ChildBlocked"
		case view["driftCondition"] == "DriftDetected":
			state, why = "DriftDetected", "DriftDetected"
		case conditionTrue(x, "DriftDetected") || view["evidence"] == "Stale":
			state, why = "Partial", "Stale"
		case onDemand(x) && conditionTrue(x, "Idle"):
			state, why = "WaitingForRequest", "RunRequired"
		case conditionTrue(x, "Ready"):
			wanted, err := Intent(x)
			resolution := obj(run["resolvedSource"])
			if err == nil && sameDefinition(x, wanted, run) && confirmed(run) && resolution["reference"] == obj(wanted["sourceRef"])["version"] && str(resolution["binding"]) != "" && (run["reason"] == "Verified" || run["reason"] == "NoChanges") {
				state, why = "Ready", str(run["reason"])
			} else {
				state, why = "Partial", "Unverified"
			}
		}
		if row["phase"] != state || row["reason"] != why || row["sequence"] != run["sequence"] || row["generation"] != x.GetGeneration() {
			row["observedAt"] = c.stamp()
		}
		row["phase"], row["reason"], row["generation"] = state, why, x.GetGeneration()
		delete(row, "observedGeneration")
		delete(row, "sequence")
		if st["observedGeneration"] != nil {
			row["observedGeneration"] = st["observedGeneration"]
		}
		if run["sequence"] != nil {
			row["sequence"] = run["sequence"]
		}
		delete(row, "previousDigest")
		delete(row, "previousRender")
		counts[state] = num(counts[state]) + 1
		if slices.Index(priorities, state) < slices.Index(priorities, phase) {
			phase, reason, childID = state, why, id
		}
	}
	status["counts"] = counts
	return c.reportParent(ctx, o, status, phase, reason, childID)
}

func destroyed(x *unstructured.Unstructured) bool {
	run := obj(obj(x.Object["status"])["execution"])
	return conditionTrue(x, "Destroyed") && confirmed(run) && run["reason"] == "Verified" && obj(run["intent"])["operation"] == "destroy" && yes(obj(obj(x.Object["spec"])["lifecycle"])["destroy"])
}

func (c compositionController) teardown(ctx context.Context, o *unstructured.Unstructured, p *render, status M, children map[string]*unstructured.Unstructured) (ctrl.Result, error) {
	spec := obj(o.Object["spec"])
	td := obj(spec["teardown"])
	deny := func(id string) (ctrl.Result, error) {
		return c.reportParent(ctx, o, status, "Blocked", "TeardownBlocked", id)
	}
	if !p.entry.AllowDestroy || yes(spec["suspend"]) || td["mode"] != "Destroy" || td["parentUID"] != string(o.GetUID()) || td["renderDigest"] != p.digest || status["renderDigest"] != p.digest || len(children) != len(p.order) {
		return deny("")
	}
	all := stackList()
	if err := c.Reader.List(ctx, all, client.InNamespace(o.GetNamespace())); err != nil {
		return done(err)
	}
	rows := rowsByID(status)
	next := ""
	for i := len(p.order) - 1; i >= 0; i-- {
		id := p.order[i]
		x := children[id]
		if x == nil {
			return deny(id)
		}
		st := obj(x.Object["status"])
		run := obj(st["execution"])
		life := obj(obj(x.Object["spec"])["lifecycle"])
		if life["deletionPolicy"] != "Destroy" || onDemand(x) || yes(obj(x.Object["spec"])["suspend"]) || x.GetAnnotations()[ownerPrefix+"renderDigest"] != p.digest || childHash(obj(x.Object["spec"])) != p.children[id].hash {
			return deny(id)
		}
		if destroyed(x) {
			rows[id]["phase"] = "Destroyed"
			rows[id]["reason"] = "Verified"
			rows[id]["generation"] = x.GetGeneration()
			continue
		}
		if yes(life["destroy"]) {
			if conditionTrue(x, "Failed") || conditionTrue(x, "ReconcileBlocked") || run["closure"] == "Unknown" {
				return deny(id)
			}
			return c.reportParent(ctx, o, status, "Teardown", "Destroying", id)
		}
		want, err := Intent(x)
		_, engine, lookup := c.resolveStackEngine(ctx, stackReference(x), o.GetNamespace())
		if err != nil || lookup != nil || !equal(engine.Snapshot(), run["integration"]) || !authorizationRequired(obj(run["integration"])) || pending(x) || !conditionTrue(x, "Ready") || !confirmed(run) || !sameDefinition(x, want, run) || obj(run["resolvedSource"])["reference"] != obj(want["sourceRef"])["version"] || str(obj(run["resolvedSource"])["binding"]) == "" || run["reason"] != "Verified" && run["reason"] != "NoChanges" {
			return deny(id)
		}
		for j := range all.Items {
			other := &all.Items[j]
			if other.GetAnnotations()[ownerPrefix+"uid"] == string(o.GetUID()) {
				continue
			}
			for _, edge := range arr(obj(other.Object["spec"])["dependsOn"]) {
				if obj(edge)["name"] == x.GetName() {
					return deny(id)
				}
			}
		}
		if next == "" {
			next = id
		}
	}
	if next == "" {
		return c.reportParent(ctx, o, status, "Destroyed", "Verified", "")
	}
	x := children[next]
	obj(obj(x.Object["spec"])["lifecycle"])["destroy"] = true
	if _, err := Intent(x); err != nil {
		return deny(next)
	}
	return c.writeChild(ctx, o, x)
}
