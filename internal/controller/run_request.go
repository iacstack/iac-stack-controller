package controller

import (
	"context"
	"crypto/sha256"
	"fmt"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode/utf8"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

const maxPendingRunRequests = 100
const pendingRunRequestAge = 24 * time.Hour

var inputKey = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_]{0,63}$`)

func RunRequestObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackRunRequest"))
	return o
}
func runRequestList() *unstructured.UnstructuredList {
	o := &unstructured.UnstructuredList{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackRunRequestList"))
	return o
}
func onDemand(o *unstructured.Unstructured) bool {
	return obj(obj(o.Object["spec"])["reconciliation"])["mode"] == "OnDemand"
}
func intentDigest(v any) string { return fmt.Sprintf("%x", sha256.Sum256([]byte(canonical(v)))) }
func requestTerminal(phase string) bool {
	switch phase {
	case "Succeeded", "Failed", "Blocked", "Rejected", "Cancelled", "Expired":
		return true
	}
	return false
}
func forbiddenOverride(key string) bool {
	k := strings.ToLower(key)
	for _, part := range []string{"credential", "password", "secret", "token", "approval", "authorization", "access_key", "private_key", "api_key", "backend", "state_key", "statekey", "workflow", "serviceaccount", "service_account", "namespace", "policy", "revision", "source", "destroy", "command", "script", "shell", "tf_args"} {
		if strings.Contains(k, part) {
			return true
		}
	}
	return false
}
func validateRunConfiguration(o *unstructured.Unstructured) error {
	spec := obj(o.Object["spec"])
	reconciliation := obj(spec["reconciliation"])
	mode := str(reconciliation["mode"])
	if mode != "" && mode != "Continuous" && mode != "OnDemand" {
		return fmt.Errorf("invalid reconciliation mode")
	}
	if driftMode, present := reconciliation["driftCheckMode"]; present {
		if mode == "OnDemand" || (driftMode != api.DriftReadOnly && driftMode != api.DriftReconcile) {
			return fmt.Errorf("driftCheckMode requires Continuous and must be ReadOnly or Reconcile")
		}
	}
	if mode == "OnDemand" {
		life := obj(spec["lifecycle"])
		if reconciliation["driftCheckInterval"] != nil || reconciliation["driftCheckSchedule"] != nil || yes(life["destroy"]) || life["deletionPolicy"] == "Destroy" {
			return fmt.Errorf("OnDemand requires Retain and no periodic drift schedule or destroy")
		}
	}
	rules := obj(spec["allowedOverrides"])
	if len(rules) > 32 {
		return fmt.Errorf("too many allowed override rules")
	}
	for key, raw := range rules {
		if !inputKey.MatchString(key) || forbiddenOverride(key) {
			return fmt.Errorf("invalid or protected override key")
		}
		base, exists := obj(spec["inputs"])[key]
		if !exists {
			return fmt.Errorf("override must name a registered input")
		}
		rule, ok := raw.(map[string]any)
		if !ok || len(rule) == 0 {
			return fmt.Errorf("invalid override rule")
		}
		for field := range rule {
			if field != "enum" && field != "pattern" && field != "maxLength" {
				return fmt.Errorf("unknown override rule field")
			}
		}
		values, pattern := arr(rule["enum"]), str(rule["pattern"])
		if len(values) == 0 && pattern == "" {
			return fmt.Errorf("an override requires an enum or pattern")
		}
		if len(values) > 16 || utf8.RuneCountInString(pattern) > 128 {
			return fmt.Errorf("override rule exceeds its limits")
		}
		if limit, present := rule["maxLength"]; present && (num(limit) < 1 || num(limit) > 256) {
			return fmt.Errorf("override length limit is invalid")
		}
		if _, text := base.(string); !text && (pattern != "" || rule["maxLength"] != nil) {
			return fmt.Errorf("text constraints require string input")
		}
		seen := map[string]bool{}
		for _, entry := range values {
			if !api.SameInputType(base, entry) || api.ValidateOverrides(M{key: entry}) != nil || seen[canonical(entry)] {
				return fmt.Errorf("invalid override enum")
			}
			seen[canonical(entry)] = true
		}
		if pattern != "" {
			if _, err := regexp.Compile("^(?:" + pattern + ")$"); err != nil {
				return fmt.Errorf("invalid override pattern")
			}
		}
	}
	return nil
}

// effectiveRequest validates every key before constructing a frozen intent.
// Values remain data: no command, identity, source or state configuration override.
func effectiveRequest(stack, request *unstructured.Unstructured, base M) (M, M, string) {
	spec := obj(request.Object["spec"])
	ref := obj(spec["stackRef"])
	for key := range spec {
		if key != "stackRef" && key != "runtimeOverrides" {
			return nil, nil, "InvalidRequest"
		}
	}
	for key := range ref {
		if key != "name" && key != "uid" && key != "generation" && key != "revisionAnnotation" {
			return nil, nil, "InvalidRequest"
		}
	}
	if request.GetUID() == "" || request.GetNamespace() != stack.GetNamespace() || ref["name"] != stack.GetName() || ref["uid"] != string(stack.GetUID()) {
		return nil, nil, "StackBindingMismatch"
	}
	if num(ref["generation"]) < 1 || num(ref["generation"]) != stack.GetGeneration() || str(ref["revisionAnnotation"]) != stack.GetAnnotations()[revision] {
		return nil, nil, "DefinitionChanged"
	}
	if !stack.GetDeletionTimestamp().IsZero() || base["operation"] != string(execengine.Apply) {
		return nil, nil, "StackUnavailable"
	}
	if err := validateRunConfiguration(stack); err != nil {
		return nil, nil, "InvalidConfiguration"
	}
	overrides := obj(spec["runtimeOverrides"])
	if value, present := spec["runtimeOverrides"]; present {
		if _, ok := value.(map[string]any); !ok {
			return nil, nil, "InvalidOverrides"
		}
	}
	if len(overrides) > 32 {
		return nil, nil, "InvalidOverrides"
	}
	rules := obj(obj(stack.Object["spec"])["allowedOverrides"])
	effective := copyMap(base)
	inputs := copyMap(obj(base["inputs"]))
	keys := make([]string, 0, len(overrides))
	for key := range overrides {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, key := range keys {
		raw := overrides[key]
		value, _ := raw.(string)
		if !inputKey.MatchString(key) || forbiddenOverride(key) || api.ValidateOverrides(M{key: raw}) != nil {
			return nil, M{"invalidKey": key}, "InvalidOverrides"
		}
		rule, allowed := rules[key].(map[string]any)
		if !allowed {
			return nil, M{"invalidKey": key}, "OverrideNotAllowed"
		}
		if _, exists := inputs[key]; !exists {
			return nil, M{"invalidKey": key}, "OverrideNotAllowed"
		}
		if !api.SameInputType(inputs[key], raw) {
			return nil, M{"invalidKey": key}, "InvalidOverrideValue"
		}
		if max := num(rule["maxLength"]); max > 0 && int64(utf8.RuneCountInString(value)) > max {
			return nil, M{"invalidKey": key}, "InvalidOverrideValue"
		}
		if values := arr(rule["enum"]); len(values) > 0 {
			found := false
			for _, entry := range values {
				if equal(entry, raw) {
					found = true
					break
				}
			}
			if !found {
				return nil, M{"invalidKey": key}, "InvalidOverrideValue"
			}
		}
		if pattern := str(rule["pattern"]); pattern != "" {
			compiled, err := regexp.Compile("^(?:" + pattern + ")$")
			if err != nil || !compiled.MatchString(value) {
				return nil, M{"invalidKey": key}, "InvalidOverrideValue"
			}
		}
		inputs[key] = raw
	}
	if api.ValidateOverrides(overrides) != nil || api.ValidateInputs(inputs) != nil {
		return nil, nil, "InvalidOverrides"
	}
	inputs = copyMap(inputs)
	binding := M{"name": request.GetName(), "uid": string(request.GetUID()), "baseIntentHash": intentDigest(base), "overridesHash": intentDigest(overrides)}
	effective["inputs"], effective["runRequest"] = inputs, binding
	return effective, binding, ""
}

func (r *Reconciler) requestStatus(ctx context.Context, request *unstructured.Unstructured, status M) error {
	status["observedGeneration"] = request.GetGeneration()
	if equal(obj(request.Object["status"]), status) {
		return nil
	}
	request.Object["status"] = status
	return r.writeStatus(ctx, request, request.GetKind() == "IaCStackCheckRequest" && status["phase"] == "Accepted", nil)
}
func (r *Reconciler) rejectRequest(ctx context.Context, request *unstructured.Unstructured, phase, reason string, detail ...M) error {
	message := "The request did not reserve an execution."
	if reason == tooLarge {
		message = envelopeMessage(errRequestTooLarge)
	}
	if len(detail) == 1 {
		if key := str(detail[0]["invalidKey"]); inputKey.MatchString(key) {
			message = "Check runtimeOverrides." + key + " against allowedOverrides and protected names."
		}
	}
	return r.requestStatus(ctx, request, M{"closure": "NotStarted", "phase": phase, "reason": reason, "message": message, "finishedAt": r.stamp(), "stackRef": copyMap(obj(obj(request.Object["spec"])["stackRef"]))})
}

// Unknown closure is not a new admission rejection or a confirmed finish.
func (r *Reconciler) blockLostRequest(ctx context.Context, request *unstructured.Unstructured, reason string) error {
	status := copyMap(obj(request.Object["status"]))
	status["phase"], status["reason"], status["message"] = "Blocked", reason, "Inspect the recorded execution before recovery; its closure is unknown."
	status["closure"] = "Unknown"
	delete(status, "finishedAt")
	return r.requestStatus(ctx, request, status)
}

func (r *Reconciler) requestCanRetry(stack *unstructured.Unstructured, run M) bool {
	if yes(run["automaticRetriesClosed"]) || run["reason"] == "ExecutionMissing" || attemptEnd(run) == "" || run["result"] != "Failed" || !stack.GetDeletionTimestamp().IsZero() {
		return false
	}
	base, err := Intent(stack)
	if err != nil || !sameDefinition(stack, base, run) {
		return false
	}
	spec, err := specOf(stack)
	if err != nil || spec.Suspend {
		return false
	}
	delay, err := retryDelay(spec.Reconciliation.RetryPolicy, num(run["attempt"]))
	return err == nil && delay > 0
}

// The Stack CAS is the reservation record. Request status is a repairable
// projection, always written before another request can replace this attempt.
func (r *Reconciler) syncRunRequest(ctx context.Context, stack *unstructured.Unstructured, run M) error {
	binding := obj(run["runRequest"])
	if len(binding) == 0 {
		return nil
	}
	request := RunRequestObject()
	err := r.Reader.Get(ctx, client.ObjectKey{Namespace: stack.GetNamespace(), Name: str(binding["name"])}, request)
	if apierrors.IsNotFound(err) {
		return nil
	}
	if err != nil {
		return err
	}
	if string(request.GetUID()) != str(binding["uid"]) {
		return nil
	}
	previous := obj(request.Object["status"])
	// A delayed reconciler may hold an older Stack snapshot while its request
	// GET sees a newer result. Never reopen a terminal record or move backwards
	// to an older attempt; the two resources have independent resourceVersions.
	if requestTerminal(str(previous["phase"])) || num(previous["sequence"]) > num(run["sequence"]) {
		return nil
	}

	phase, reason := "Accepted", "Reserved"
	status := M{"phase": phase, "reason": reason, "stackRef": copyMap(obj(obj(request.Object["spec"])["stackRef"])), "sequence": run["sequence"], "attempt": run["attempt"], "baseIntentHash": binding["baseIntentHash"], "overridesHash": binding["overridesHash"], "intentHash": run["intentHash"], "acceptedAt": run["requestAcceptedAt"]}
	workflow := M{"name": run["workflow"], "namespace": obj(run["integration"])["namespace"]}
	if uid := str(run["workflowUID"]); uid != "" {
		workflow["uid"] = uid
	}
	if num(previous["sequence"]) == num(run["sequence"]) {
		known := obj(previous["workflow"])
		if workflow["name"] == known["name"] && str(workflow["uid"]) == "" && str(known["uid"]) != "" {
			workflow["uid"] = known["uid"]
		}
	}
	status["workflow"] = workflow
	if at := str(obj(request.Object["status"])["startedAt"]); at != "" {
		status["startedAt"] = at
	}
	if yes(run["created"]) && run["phase"] != string(execengine.Pending) {
		phase, reason = "Running", "Executing"
		if at := str(obj(request.Object["status"])["startedAt"]); at != "" {
			status["startedAt"] = at
		} else {
			status["startedAt"] = r.stamp()
		}
	}
	if attemptEnd(run) != "" {
		reason = str(run["reason"])
		switch str(run["result"]) {
		case "RunSucceeded":
			phase = "Succeeded"
			if original := str(run["requestResultReason"]); original != "" {
				reason = original
			}
		case "Failed":
			if r.requestCanRetry(stack, run) {
				phase, reason = "Accepted", "RetryScheduled"
			} else {
				phase = "Failed"
			}
		default:
			phase = "Blocked"
			if run["phase"] == string(execengine.Cancelled) {
				phase = "Cancelled"
			}
		}
		if requestTerminal(phase) {
			status["finishedAt"] = run["finishedAt"]
		}
	}
	if num(previous["sequence"]) == num(run["sequence"]) {
		if previous["phase"] == "Running" && phase == "Accepted" && reason != "RetryScheduled" {
			return nil
		}
		if previous["reason"] == "RetryScheduled" && attemptEnd(run) == "" {
			return nil
		}
	}
	if yes(run["invalidExecution"]) {
		phase, reason = "Blocked", "ExecutionIdentityMismatch"
		delete(status, "finishedAt")
	}
	status["phase"], status["reason"] = phase, reason
	requestClosure(run, status)
	return r.requestStatus(ctx, request, status)
}

func (r *Reconciler) frozenRequestCurrent(ctx context.Context, stack *unstructured.Unstructured, run M) (current, open bool, err error) {
	binding := obj(run["runRequest"])
	if len(binding) == 0 {
		return true, false, nil
	}
	request := RunRequestObject()
	err = r.Reader.Get(ctx, client.ObjectKey{Namespace: stack.GetNamespace(), Name: str(binding["name"])}, request)
	if apierrors.IsNotFound(err) {
		return false, false, nil
	}
	if err != nil {
		return false, false, err
	}
	if !request.GetDeletionTimestamp().IsZero() {
		return false, false, nil
	}
	open = !requestTerminal(str(obj(request.Object["status"])["phase"]))
	if !open && !yes(run["delegated"]) && attemptEnd(run) == "" {
		return false, false, nil
	}

	base, err := Intent(stack)
	if err != nil {
		return false, false, nil
	}
	if !sameDefinition(stack, base, run) {
		return false, false, nil
	}
	// Admission used the original generation. Only an already reserved
	// request may be revalidated against that immutable snapshot.
	frozen := stack.DeepCopy()
	frozen.SetGeneration(num(obj(run["baseIntent"])["generation"]))
	base["generation"] = frozen.GetGeneration()
	if len(obj(base["inputRefs"])) > 0 || base["executionData"] != nil || obj(run["baseIntent"])["executionData"] != nil {
		saved := obj(run["baseIntent"])
		if !equal(comparableDefinitionIntent(saved), comparableDefinitionIntent(base)) {
			return false, false, nil
		}
		base = copyMap(saved)
	}
	effective, ref, reason := effectiveRequest(frozen, request, base)
	return reason == "" && equal(base, run["baseIntent"]) && equal(ref, binding) && equal(effective, run["intent"]), open, nil
}

func (r *Reconciler) queuedRequests(ctx context.Context, stack *unstructured.Unstructured) ([]*unstructured.Unstructured, error) {
	list := runRequestList()
	if err := r.listFor(ctx, "run_queue", list, client.InNamespace(stack.GetNamespace())); err != nil {
		return nil, err
	}
	pending := []*unstructured.Unstructured{}
	for i := range list.Items {
		request := &list.Items[i]
		spec := obj(request.Object["spec"])
		status := obj(request.Object["status"])
		if obj(spec["stackRef"])["name"] != stack.GetName() || requestTerminal(str(status["phase"])) || str(status["acceptedAt"]) != "" {
			continue
		}
		if !request.GetDeletionTimestamp().IsZero() {
			continue
		}
		pending = append(pending, request)
	}
	sort.Slice(pending, func(i, j int) bool {
		a, b := pending[i], pending[j]
		at, bt := a.GetCreationTimestamp(), b.GetCreationTimestamp()
		if !at.Equal(&bt) {
			return at.Before(&bt)
		}
		if a.GetName() != b.GetName() {
			return a.GetName() < b.GetName()
		}
		return string(a.GetUID()) < string(b.GetUID())
	})
	return pending, nil
}

func (r *Reconciler) pendingIndividualRequest(ctx context.Context, stack *unstructured.Unstructured, base M) (*unstructured.Unstructured, M, M, error) {
	pending, err := r.queuedRequests(ctx, stack)
	if err != nil {
		return nil, nil, nil, err
	}
	var selected *unstructured.Unstructured
	var selectedIntent, selectedRef M
	eligible := 0
	for _, request := range pending {
		effective, ref, reason := effectiveRequest(stack, request, base)
		phase := "Rejected"
		switch {
		case reason != "":
		case !request.GetCreationTimestamp().Time.IsZero() && !r.clock().Before(request.GetCreationTimestamp().Add(pendingRunRequestAge)):
			phase, reason = "Expired", "RequestExpired"
		case eligible >= maxPendingRunRequests:
			reason = "BacklogLimit"
		default:
			eligible++
			if selected == nil {
				selected, selectedIntent, selectedRef = request, effective, ref
			}
			continue
		}
		if err := r.rejectRequest(ctx, request, phase, reason, ref); err != nil {
			return nil, nil, nil, err
		}
	}
	return selected, selectedIntent, selectedRef, nil
}

type baseProof struct {
	hash, reason string
	sequence     int64
}

// A proof is evidence from an earlier base attempt, never this request.
func readBaseProof(run M) (baseProof, bool) {
	raw := obj(run["verifiedBase"])
	current, _ := run["sequence"].(int64)
	seq, _ := raw["sequence"].(int64)
	p := baseProof{str(raw["hash"]), str(raw["reason"]), seq}
	return p, p.sequence > 0 && p.sequence < current && (p.reason == "Verified" || p.reason == "NoChanges") &&
		len(obj(run["baseIntent"])) > 0 && p.hash == intentDigest(run["baseIntent"])
}

// An individual operation can preserve a previously verified base. It
// never creates proof of base convergence by itself.
func preservesBase(run M, applying bool) bool {
	if _, ok := readBaseProof(run); !ok || len(obj(run["runRequest"])) == 0 || !confirmed(run) {
		return false
	}
	if run["result"] == "Failed" && run["reason"] == "ExecutionFailed" {
		return !applying
	}
	if run["result"] != "RunSucceeded" || run["reason"] != "RunSucceeded" {
		return false
	}
	if applying {
		return run["requestResultReason"] == "Verified" && equal(obj(run["intent"])["inputs"], obj(run["baseIntent"])["inputs"])
	}
	return run["requestResultReason"] == "NoChanges"
}

func (r *Reconciler) reserveIndividualAttempt(ctx context.Context, stack *unstructured.Unstructured, status, old M, target desiredExecution, intent, ref M, slot M, request *unstructured.Unstructured) (ctrl.Result, error) {
	trigger := "RunRequest"
	if slot != nil {
		trigger = "OnDemand"
	}
	next := execution(intent, old, trigger, 0)
	next["definitionDigest"] = execengine.DefinitionDigest(stack)
	next["integration"], next["workflowRef"] = target.engine.Snapshot(), target.alias
	if len(ref) > 0 {
		next["runRequest"], next["baseIntent"], next["requestAcceptedAt"] = ref, copyMap(target.intent), r.stamp()
	}
	if binding := str(obj(status["resolvedSource"])["binding"]); binding != "" {
		next["binding"] = binding
	}
	oldBase := old["intent"]
	if len(obj(old["runRequest"])) > 0 {
		oldBase = old["baseIntent"]
	}
	if effectiveDefinitionEqual(target.intent, obj(oldBase)) || (len(obj(target.intent["inputRefs"])) == 0 && sameDefinition(stack, target.intent, old)) {
		if len(ref) > 0 && !onDemand(stack) && equal(old["integration"], next["integration"]) && old["workflowRef"] == target.alias {
			if old["result"] == "Ready" && confirmed(old) && (old["reason"] == "Verified" || old["reason"] == "NoChanges") && num(old["sequence"]) > 0 {
				next["verifiedBase"] = M{"hash": intentDigest(target.intent), "reason": old["reason"], "sequence": old["sequence"]}
			} else if preservesBase(old, claimed(status, old)) {
				proof := copyMap(obj(old["verifiedBase"]))
				proof["hash"] = intentDigest(target.intent)
				next["verifiedBase"] = proof
			}
		}
		if pin := fallback(str(obj(old["resolvedSource"])["reference"]), str(old["pinnedReference"])); pin != "" {
			next["pinnedReference"] = pin
		}
	}
	if r.Platform.Composition.Enabled && stack.GetAnnotations()[ownerPrefix+"uid"] != "" && next["pinnedReference"] == nil {
		next["pinnedReference"] = obj(obj(next["intent"])["sourceRef"])["version"]
	}
	if _, err := reservationRequest(stack, next); err != nil {
		if request != nil {
			return again(r.rejectRequest(ctx, request, "Rejected", envelopeReason(err)))
		}
		return done(r.report(ctx, stack, "ReconcileBlocked", envelopeReason(err), envelopeMessage(err), M{}))
	}
	values := M{"execution": next, "claim": nil, "result": M{}}
	if slot != nil {
		slot["workflow"], slot["acceptedAt"] = next["workflow"], r.stamp()
		values["lastReconcileRequest"] = slot
	}
	return again(r.report(ctx, stack, "Reconciling", "Scheduling", str(next["workflow"]), values))
}

// reconcileRequestedAttempt owns only opt-in individual scheduling and Idle.
// Continuous scheduling, slot requests and retries retain their existing path.
func (r *Reconciler) reconcileRequestedAttempt(ctx context.Context, stack *unstructured.Unstructured, status, run M, target desiredExecution, c attemptConditions) (bool, ctrl.Result, error) {
	handled := func(result ctrl.Result, err error) (bool, ctrl.Result, error) { return true, result, err }
	if !stack.GetDeletionTimestamp().IsZero() {
		return false, ctrl.Result{}, nil
	}
	if onDemand(stack) && !authorizationRequired(target.engine.Snapshot()) {
		result, err := done(r.report(ctx, stack, "ReconcileBlocked", "AuthorizationRequired", "OnDemand requires the technical authorization and claim contract.", M{}))
		return handled(result, err)
	}
	if c.requestRetry && !c.changed {
		return false, ctrl.Result{}, nil
	}
	if !onDemand(stack) && c.changed {
		return false, ctrl.Result{}, nil
	}
	if c.suspended {
		if !onDemand(stack) {
			return false, ctrl.Result{}, nil
		}
		result, err := done(r.report(ctx, stack, "ReconcilePending", "Suspended", "New executions are suspended.", M{}))
		return handled(result, err)
	}
	if c.dependency != "" {
		if !onDemand(stack) {
			return false, ctrl.Result{}, nil
		}
		result, err := done(r.report(ctx, stack, "ReconcilePending", c.dependency, "Dependencies are not ready.", M{}))
		return handled(result, err)
	}
	request, effective, ref, err := r.pendingIndividualRequest(ctx, stack, target.intent)
	if err != nil {
		return true, ctrl.Result{}, err
	}
	if request != nil {
		if !authorizationRequired(target.engine.Snapshot()) {
			return true, ctrl.Result{}, r.rejectRequest(ctx, request, "Rejected", "AuthorizationRequired")
		}
		result, err := r.reserveIndividualAttempt(ctx, stack, status, run, target, effective, ref, nil, request)
		return handled(result, err)
	}
	if !onDemand(stack) {
		return false, ctrl.Result{}, nil
	}
	slot, err := r.pendingReconcileRequest(ctx, stack, status)
	if err != nil {
		return true, ctrl.Result{}, err
	}
	if slot != nil {
		result, err := r.reserveIndividualAttempt(ctx, stack, status, run, target, target.intent, nil, slot, nil)
		return handled(result, err)
	}
	if !c.changed && len(run) > 0 {
		if run["result"] == "Failed" && len(obj(run["runRequest"])) == 0 {
			return false, ctrl.Result{}, nil
		}
		return handled(ctrl.Result{}, nil)
	}
	result, err := done(r.report(ctx, stack, "Idle", "OnDemandIdle", "Definition registered; waiting for an explicit request.", M{}))
	return handled(result, err)
}

// RunRequestReconciler repairs request diagnostics and rejects invalid or missing
// targets even when no Stack reconciliation can run. It never creates a workflow.
type RunRequestReconciler struct{ Parent *Reconciler }

func (rr *RunRequestReconciler) Reconcile(ctx context.Context, key ctrl.Request) (ctrl.Result, error) {
	r := rr.Parent
	if !r.watchesNamespace(key.Namespace) {
		return done(nil)
	}
	request := RunRequestObject()
	if err := r.Reader.Get(ctx, key.NamespacedName, request); err != nil {
		return done(client.IgnoreNotFound(err))
	}
	if requestTerminal(str(obj(request.Object["status"])["phase"])) {
		return done(nil)
	}
	stack := StackObject()
	stackKey := client.ObjectKey{Namespace: request.GetNamespace(), Name: str(obj(obj(request.Object["spec"])["stackRef"])["name"])}
	err := r.Reader.Get(ctx, stackKey, stack)
	if apierrors.IsNotFound(err) {
		if str(obj(request.Object["status"])["acceptedAt"]) != "" {
			return done(r.blockLostRequest(ctx, request, "StackNotFound"))
		}
		return done(r.rejectRequest(ctx, request, "Rejected", "StackNotFound"))
	}
	if err != nil {
		return done(err)
	}
	run := obj(obj(stack.Object["status"])["execution"])
	if ref := obj(run["runRequest"]); ref["uid"] == string(request.GetUID()) && ref["name"] == request.GetName() {
		return done(r.syncRunRequest(ctx, stack, run))
	}
	if str(obj(request.Object["status"])["acceptedAt"]) != "" {
		return done(r.blockLostRequest(ctx, request, "ExecutionBindingLost"))
	}
	base, err := Intent(stack)
	if err != nil {
		return done(r.rejectRequest(ctx, request, "Rejected", "InvalidConfiguration"))
	}
	_, detail, reason := effectiveRequest(stack, request, base)
	if reason != "" {
		return done(r.rejectRequest(ctx, request, "Rejected", reason, detail))
	}
	workflowRef := stackReference(stack)
	_, engine, engineErr := r.resolveStackEngine(ctx, workflowRef, stack.GetNamespace())
	if engineErr != nil {
		return done(r.rejectRequest(ctx, request, "Rejected", "UnknownWorkflow"))
	}
	if !authorizationRequired(engine.Snapshot()) {
		return done(r.rejectRequest(ctx, request, "Rejected", "AuthorizationRequired"))
	}
	if !request.GetCreationTimestamp().Time.IsZero() && !r.clock().Before(request.GetCreationTimestamp().Add(pendingRunRequestAge)) {
		return done(r.rejectRequest(ctx, request, "Expired", "RequestExpired"))
	}
	queue, err := r.queuedRequests(ctx, stack)
	if err != nil {
		return done(err)
	}
	eligible := 0
	for _, entry := range queue {
		_, _, why := effectiveRequest(stack, entry, base)
		if why != "" || (!entry.GetCreationTimestamp().Time.IsZero() && !r.clock().Before(entry.GetCreationTimestamp().Add(pendingRunRequestAge))) {
			continue
		}
		if entry.GetUID() == request.GetUID() {
			if eligible >= maxPendingRunRequests {
				return done(r.rejectRequest(ctx, request, "Rejected", "BacklogLimit"))
			}
			break
		}
		eligible++
	}
	phase, reason := "Pending", "Queued"
	if yes(obj(stack.Object["spec"])["suspend"]) || str(run["workflow"]) != "" && attemptEnd(run) == "" {
		phase, reason = "WaitingForExecution", "StackBusy"
	}
	spec, err := specOf(stack)
	if err != nil {
		return done(err)
	}
	all := stackList()
	if err := r.listFor(ctx, "run_dependencies", all, client.InNamespace(stack.GetNamespace())); err != nil {
		return done(err)
	}
	if dependency := dependencyReason(all.Items, stack, spec, string(execengine.Apply)); dependency != "" {
		phase, reason = "WaitingForDependencies", dependency
	}
	err = r.requestStatus(ctx, request, M{"phase": phase, "reason": reason, "stackRef": copyMap(obj(obj(request.Object["spec"])["stackRef"]))})
	return ctrl.Result{RequeueAfter: 30 * time.Second}, err
}
