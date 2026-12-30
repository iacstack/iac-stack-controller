package controller

import (
	"context"
	"regexp"
	"sort"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/readonly"
	corev1 "k8s.io/api/core/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

var imageDigest = regexp.MustCompile("^[a-z0-9./:_-]+@sha256:[a-f0-9]{64}$")

func checkObject() *unstructured.Unstructured { return ex.Object("IaCStackCheckRequest") }

type checkReconciler struct{ r *Reconciler }

const checkQueueLimit = 16

func (r *Reconciler) checkQueue(ctx context.Context, s, q *unstructured.Unstructured) (int, error) {
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(api.GroupVersion.WithKind("IaCStackCheckRequestList"))
	if err := r.listFor(ctx, "check_queue", list, client.InNamespace(s.GetNamespace())); err != nil {
		return -1, err
	}
	items := list.Items[:0]
	for _, entry := range list.Items {
		if obj(obj(entry.Object["spec"])["stackRef"])["uid"] == string(s.GetUID()) && !requestTerminal(str(obj(entry.Object["status"])["phase"])) && entry.GetDeletionTimestamp().IsZero() {
			items = append(items, entry)
		}
	}
	if q == nil {
		return len(items), nil
	}
	sort.Slice(items, func(i, j int) bool {
		a, b := items[i].GetCreationTimestamp().Time, items[j].GetCreationTimestamp().Time
		if a.Equal(b) {
			return items[i].GetName() < items[j].GetName()
		}
		return a.Before(b)
	})
	for i := range items {
		if items[i].GetUID() == q.GetUID() {
			return i, nil
		}
	}
	return -1, nil
}

func (c checkReconciler) Reconcile(ctx context.Context, k ctrl.Request) (ctrl.Result, error) {
	r := c.r
	if !r.watchesNamespace(k.Namespace) {
		return done(nil)
	}
	q := checkObject()
	if err := r.Reader.Get(ctx, k.NamespacedName, q); err != nil {
		return done(client.IgnoreNotFound(err))
	}
	prev := obj(q.Object["status"])
	spec := obj(q.Object["spec"])
	ref := obj(spec["stackRef"])
	if requestTerminal(str(prev["phase"])) || !q.GetDeletionTimestamp().IsZero() {
		return done(nil)
	}
	status := copyMap(prev)
	status["eventID"] = intentDigest([]any{q.GetNamespace(), q.GetName(), spec})
	report := func(phase, reason string) (ctrl.Result, error) {
		status["phase"], status["reason"] = phase, reason
		delay := 5 * time.Second
		if requestTerminal(phase) {
			delay = 0
			if status["closure"] == nil {
				status["closure"] = "NotStarted"
			} else if status["closure"] == "Active" {
				status["closure"] = "Unknown"
			}
		} else if phase == "Waiting" {
			delay = 15 * time.Second
		}
		return ctrl.Result{RequeueAfter: delay}, r.requestStatus(ctx, q, copyMap(status))
	}
	reject := func(reason string) (ctrl.Result, error) {
		if status["acceptedAt"] != nil {
			return report("Blocked", reason)
		}
		return report("Rejected", reason)
	}
	s := stackObject()
	err := r.Reader.Get(ctx, client.ObjectKey{Namespace: q.GetNamespace(), Name: str(ref["name"])}, s)
	if apierrors.IsNotFound(err) {
		return reject("StackNotFound")
	}
	if err != nil {
		return done(err)
	}
	ss := obj(s.Object["status"])
	run := obj(ss["execution"])
	reservation := obj(ss["check"])
	reserved := reservation["phase"] == "Reserved" && reservation["uid"] == string(q.GetUID())
	scheduled := len(q.GetName()) == len(scheduledCheckPrefix)+48 && strings.HasPrefix(q.GetName(), scheduledCheckPrefix)
	if scheduled && !reserved {
		// Only the scheduling CAS can grant a scheduled UID. A watch may
		// observe CREATE a few milliseconds before the Stack update.
		if status["acceptedAt"] == nil && r.clock().Before(q.GetCreationTimestamp().Add(30*time.Second)) {
			return ctrl.Result{RequeueAfter: 2 * time.Second}, nil
		}
		return reject("LostReservation")
	}
	if scheduled && (reservation["trigger"] != "DriftCheck" || reservation["name"] != q.GetName() || !ex.ReadOnlyDrift(s)) {
		return reject("StaleTarget")
	}
	base, err := Intent(s)
	if err != nil || !s.GetDeletionTimestamp().IsZero() || spec["operation"] != "Check" || s.GetUID() == "" || q.GetUID() == "" || base["operation"] != "apply" || onDemand(s) {
		return reject("UnsupportedTarget")
	}
	alias, eng, err := r.resolveStackEngine(ctx, str(obj(base["workflowRef"])["name"]), s.GetNamespace())
	profile, supported := r.checkProfile(alias, eng)
	if err != nil || !supported {
		return reject("UnsupportedIntegration")
	}
	caps := r.capabilities(alias, eng, base, s)
	source := obj(spec["upstream"])
	if !equal(spec, checkSpec(s, caps, source)) {
		return reject("StaleTarget")
	}
	if len(source) > 0 {
		parent := stackObject()
		parentName := str(source["name"])
		if !subscribed(s, parentName) || q.GetName() != eventName(source, string(s.GetUID())) {
			return reject("InvalidSubscription")
		}
		err = r.Reader.Get(ctx, client.ObjectKey{Namespace: k.Namespace, Name: parentName}, parent)
		if apierrors.IsNotFound(err) {
			return reject("StaleSource")
		}
		if err != nil {
			return done(err)
		}
		if source["version"] == "v2" && prev["deliveryUID"] != string(q.GetUID()) {
			delivery := obj(obj(obj(parent.Object["status"])["outputContractV2"])["delivery"])
			if yes(delivery["started"]) && delivery["name"] == q.GetName() && delivery["digest"] == intentDigest(spec) {
				return ctrl.Result{RequeueAfter: time.Second}, nil
			}
			return reject("InvalidSubscription")
		}
		upRun := obj(obj(parent.Object["status"])["execution"])
		upAlias, upEngine, e := r.resolveStackEngine(ctx, stackReference(parent), k.Namespace)
		if e != nil || upAlias != upRun["workflowRef"] || !equal(upRun["integration"], upEngine.Snapshot()) || !equal(source, r.selectedEvent(parent, s, profile)) {
			return reject("StaleSource")
		}
	} else if len(q.GetName()) >= 7 && q.GetName()[:7] == "impact-" {
		return reject("InvalidSubscription")
	}
	if !reserved && status["acceptedAt"] != nil {
		return reject("LostReservation")
	}
	if !reserved {
		if !q.GetCreationTimestamp().Time.IsZero() && !r.clock().Before(q.GetCreationTimestamp().Add(24*time.Hour)) {
			return reject("Expired")
		}
		pos, err := r.checkQueue(ctx, s, q)
		if err != nil {
			return done(err)
		}
		if pos >= checkQueueLimit {
			return reject("QueueFull")
		}
		if pos != 0 || reservation["phase"] == "Reserved" {
			return report("Waiting", "Queued")
		}
	}
	config, err := specOf(s)
	if err != nil {
		return reject("InvalidDefinition")
	}
	all := stackList()
	if err := r.listFor(ctx, "check_dependencies", all, client.InNamespace(k.Namespace)); err != nil {
		return done(err)
	}
	reason := dependencyReason(all.Items, s, config, "apply")
	if reason == "DependencyCycle" {
		return reject(reason)
	}
	if config.Suspend {
		reason = "Suspended"
	}
	if reason == "" && (!conditionTrue(s, "Ready") || !sameDefinition(s, base, run) || (run["result"] != "Ready" && !preservesBase(run, claimed(ss, run))) || run["closure"] != "Confirmed" || !equal(run["integration"], eng.Snapshot()) || run["workflowRef"] != alias || attemptEnd(run) == "") {
		reason = "WaitingForReady"
	}
	if reason != "" {
		if reserved {
			return reject(reason)
		}
		return report("Waiting", reason)
	}
	resolved := obj(run["resolvedSource"])
	if len(obj(run["runRequest"])) > 0 {
		resolved = obj(ss["resolvedSource"])
	}
	if spec["resolutionHash"] != intentDigest(resolved) || !ex.ValidOpaque(str(resolved["reference"])) || !ex.ValidOpaque(str(resolved["binding"])) {
		return reject("UnresolvedTarget")
	}
	if !reserved {
		// Competes with the existing scheduler and claim on one Stack resourceVersion.
		next := copyMap(ss)
		next["check"] = M{"name": q.GetName(), "uid": string(q.GetUID()), "phase": "Reserved", "eventID": status["eventID"], "baseWorkflowUID": run["workflowUID"], "resolutionHash": intentDigest(resolved), "acceptedAt": r.stamp()}
		if r.Platform.History.Enabled {
			record := obj(next["check"])
			record["trigger"] = "Check"
			if len(source) > 0 {
				record["trigger"] = "OutputChange"
			}
			freezeCheck(s, record, run, caps)
		}
		s.Object["status"] = next
		return again(r.Status().Update(ctx, s))
	}
	if reservation["eventID"] != status["eventID"] || reservation["baseWorkflowUID"] != run["workflowUID"] || reservation["resolutionHash"] != intentDigest(resolved) {
		return reject("StaleTarget")
	}
	a := readonly.Attempt{Name: "check-" + intentDigest([]any{q.GetUID(), status["eventID"]})[:40], Namespace: str(eng.Snapshot()["namespace"]), Engine: str(caps["engine"]), Account: profile.Account, Executor: profile.Executor, Image: profile.Image, Stack: s.GetName(), StackNS: s.GetNamespace(), StackUID: string(s.GetUID()), RequestUID: string(q.GetUID()), EventID: str(status["eventID"]), Spec: spec, Resolution: resolved}
	native := a.Object()
	err = r.Reader.Get(ctx, client.ObjectKey{Namespace: a.Namespace, Name: a.Name}, native)
	if !apierrors.IsNotFound(err) && err != nil {
		return done(err)
	}
	if status["acceptedAt"] == nil {
		if err == nil {
			return reject("ExecutionNameConflict")
		}
		var sa corev1.ServiceAccount
		err = r.Reader.Get(ctx, client.ObjectKey{Namespace: a.Namespace, Name: a.Account}, &sa)
		if err != nil && !apierrors.IsNotFound(err) && !apierrors.IsForbidden(err) {
			return done(err)
		}
		if err != nil || string(sa.UID) != profile.AccountUID || sa.AutomountServiceAccountToken == nil || *sa.AutomountServiceAccountToken || len(sa.Secrets) != 0 || !sa.DeletionTimestamp.IsZero() {
			return reject("UnsafeCheckIdentity")
		}
		status["acceptedAt"], status["closure"], status["workflow"], status["namespace"], status["engine"] = reservation["acceptedAt"], "Active", a.Name, a.Namespace, a.Engine
		// Exactly the CAS winner may submit. Recovery can observe, never resubmit.
		if _, err := report("Accepted", "Submitting"); err != nil {
			return done(err)
		}
		body := a.Body()
		if err := r.Create(ctx, body); err != nil {
			return done(err)
		}
		if body.GetUID() == "" {
			return reject("ExecutionIdentityMismatch")
		}
		status["workflowUID"] = string(body.GetUID())
		return report("Running", "Checking")
	}
	if apierrors.IsNotFound(err) {
		return reject("ExecutionMissing")
	}
	if str(status["workflowUID"]) == "" || status["workflowUID"] != string(native.GetUID()) {
		return reject("ExecutionIdentityMismatch")
	}
	phase, outcome, err := a.Observe(ctx, r.Reader, native)
	if err != nil {
		return done(err)
	}
	if phase != "Blocked" {
		status["workflowUID"] = string(native.GetUID())
	}
	if phase == "Succeeded" || phase == "Failed" {
		status["closure"], status["finishedAt"] = "Confirmed", r.stamp()
	}
	return report(phase, outcome)
}
