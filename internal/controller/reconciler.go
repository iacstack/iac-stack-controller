package controller

import (
	"context"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"slices"
	"time"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/observability"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/log"
)

const retryAnnotation = "iacstack.io/retry-execution"

type Reconciler struct {
	Platform PlatformConfig
	client.Client
	Windows            Calendar
	Checks             map[string]CheckProfile
	Reader             client.Reader // Leitura consistente antes de decisões de autorização.
	Engines            map[string]execengine.Engine
	Native             map[string]NativeProfile
	NativeCache        client.Reader
	DefaultWorkflow    string
	StackNamespace     string
	WatchAllNamespaces bool
	Now                func() time.Time
	Observer           *observability.Observer
}

// resolveEngine uses only installation-authorized aliases. It never mutates the
// reconciler: concurrent stacks may use different integrations.
// resolveStackEngine pins an optional namespace-aware integration before taking its snapshot.
func (r *Reconciler) resolveStackEngine(ctx context.Context, name, namespace string) (string, execengine.Engine, error) {
	profile, native := r.nativeProfile(namespace)
	if _, static := r.Engines[name]; !static && name != "" && native && profile.Namespace != "" {
		engine, err := r.nativeEngine(ctx, name, namespace)
		return name, engine, err
	}
	alias, engine, err := r.resolveEngine(name)
	if err != nil {
		return alias, nil, err
	}
	if resolver, ok := engine.(interface {
		ForStackNamespace(string) (execengine.Engine, error)
	}); ok {
		engine, err = resolver.ForStackNamespace(namespace)
	}
	return alias, engine, err
}

func (r *Reconciler) resolveEngine(name string) (string, execengine.Engine, error) {
	if name == "" {
		name = r.DefaultWorkflow
	}
	engine, ok := r.Engines[name]
	if !ok || engine == nil {
		return name, nil, fmt.Errorf("integração de Workflow não cadastrada: %s", name)
	}
	return name, engine, engine.Validate()
}

func authorizationRequired(snapshot M) bool {
	enabled, explicit := snapshot["authorizationRequired"].(bool)
	return !explicit || enabled
}

func (r *Reconciler) clock() time.Time {
	if r.Now != nil {
		return r.Now().UTC()
	}
	return time.Now().UTC()
}
func (r *Reconciler) stamp() string { return r.clock().Format(time.RFC3339) }

// O status inteiro é atualizado com resourceVersion. Isso impede sobrescrever
// o claim feito pelo runner entre a leitura e a escrita.
func (r *Reconciler) report(ctx context.Context, o *unstructured.Unstructured, kind, reason, message string, values M) error {
	old := obj(o.Object["status"])
	status := copyMap(old)
	for k, v := range values {
		if v == nil {
			delete(status, k)
			continue
		}
		status[k] = v
	}
	item := M{"type": kind, "status": "True", "reason": reason, "message": message, "observedGeneration": o.GetGeneration(), "lastTransitionTime": r.stamp()}
	// Mantém a condição corrente em primeiro lugar (contrato dos labs), e
	// conserva as demais condições com False e seus tempos de transição.
	conditions := []any{item}
	for _, v := range arr(old["conditions"]) {
		c := copyMap(obj(v))
		if c["type"] == kind {
			if c["status"] == "True" {
				item["lastTransitionTime"] = c["lastTransitionTime"]
			}
			continue
		}
		if c["status"] != "False" {
			c["lastTransitionTime"] = r.stamp()
		}
		c["status"] = "False"
		c["observedGeneration"] = o.GetGeneration()
		conditions = append(conditions, c)
	}
	status["observedGeneration"] = o.GetGeneration()
	status["conditions"] = conditions
	run := obj(status["execution"])
	if len(run) > 0 {
		run["closure"] = closure(run, reason)
		if reason != windowWait {
			delete(run, "nextAllowedWindow")
		}
		switch {
		case reason == tooLarge || reason == "InvalidIntent" || reason == "UnknownWorkflow" || reason == "IntegrationChanged" || reason == "ExecutionMissing" || reason == "InvalidExecution":
			projectRetry(run, reason)
		case attemptEnd(run) == "":
			projectRetry(run, "ExecutionActive")
		case run["reason"] != "ExecutionFailed":
			block, _ := r.retryBlock(ctx, o, run, desiredExecution{}, attemptConditions{})
			projectRetry(run, block)
		case run["retryEligible"] == nil:
			projectRetry(run, "EvidenceUnavailable")
		}
	}
	if run["approval"] != nil || run["reviewBinding"] != nil {
		view := o.DeepCopy()
		view.Object["status"] = status
		if b := execengine.ReviewBinding(view, run, r.clock()); b != nil {
			run["reviewBinding"] = b
		} else {
			delete(run, "reviewBinding")
		}
	}
	r.bindAttempt(o, old, status)
	projectPublicOutputs(o, status)
	if r.Platform.OutputContracts.Enabled {
		projectContract(o, status)
	}
	projectExecutionData(o, status)
	observability.EnrichStatus(old, status, r.clock())
	view := o.DeepCopy()
	view.Object["status"] = status
	status["summary"] = summary.Project(view, r.clock())
	if equal(status, old) {
		return nil
	}
	o.Object["status"] = status
	prior := obj(old["execution"])
	reserve := run["sequence"] != prior["sequence"] || (run["authorization"] != nil && (run["authorization"] != prior["authorization"] || !equal(run["grant"], prior["grant"]))) || status["claim"] != nil && !equal(status["claim"], old["claim"]) || yes(run["launchAttempted"]) && !yes(prior["launchAttempted"])
	e := r.writeStatus(ctx, o, reserve, old)
	if e == nil {
		committed := obj(o.Object["status"])
		r.Observer.Committed(ctx, o, old, committed)
		if v := obj(committed["outputContractV2"]); v["reason"] == "OutputContractTooLarge" && !equal(v, old["outputContractV2"]) {
			r.refusal(ctx, o, "publication", "OutputContractTooLarge")
		}
		if pub := obj(committed["outputPublication"]); pub["state"] != nil && pub["state"] != "Fresh" && (reason == "Verified" || reason == "NoChanges") && attemptEnd(prior) == "" && attemptEnd(run) != "" {
			r.refusal(ctx, o, "outputs", "Unavailable")
		}
	}
	return e
}
func again(e error) (ctrl.Result, error) { return ctrl.Result{Requeue: true}, e }
func done(e error) (ctrl.Result, error)  { return ctrl.Result{}, e }
func (r *Reconciler) Reconcile(ctx context.Context, req ctrl.Request) (result ctrl.Result, reconcileErr error) {
	if !r.watchesNamespace(req.Namespace) {
		return done(nil)
	}
	o := stackObject()
	if e := r.Reader.Get(ctx, req.NamespacedName, o); e != nil {
		return done(client.IgnoreNotFound(e))
	}
	logger := log.FromContext(ctx).WithValues("stack", o.GetName(), "namespace", o.GetNamespace(), "uid", string(o.GetUID()), "generation", o.GetGeneration())
	ctx = log.IntoContext(ctx, logger)
	logger.V(1).Info("reconciliation started", "event", "reconcile.started")
	status := obj(o.Object["status"])
	run := copyMap(obj(status["execution"]))
	deleting := !o.GetDeletionTimestamp().IsZero()
	if deleting && !slices.Contains(o.GetFinalizers(), finalizer) {
		return done(nil)
	}
	// Reject inconsistent evidence before receipt repair, cancellation, grant or
	// dispatch. A malformed attempt is not an empty slot or proof of no claim.
	claim := readClaim(status, run)
	end, valid := readClosure(run)
	if !valid || claim == claimInconsistent || (status["execution"] != nil && len(run) == 0) ||
		(run["closure"] == "Confirmed" && end.finished.IsZero()) {
		return done(r.report(ctx, o, "ReconcileBlocked", "InvalidExecution", "Inspect the inconsistent execution evidence before recovery.", M{}))
	}
	if err := r.syncRetry(ctx, o, run); err != nil {
		return done(err)
	}
	if err := r.syncRunRequest(ctx, o, run); err != nil {
		return done(err)
	}
	d, e := Intent(o)
	s, se := specOf(o)
	if e == nil {
		e = se
	}
	if e == nil && !r.Platform.OutputContracts.Enabled && !deleting {
		for _, edge := range s.DependsOn {
			if edge.CheckOutputKeys != nil {
				e = fmt.Errorf("output contracts disabled")
				break
			}
		}
	}
	var drift driftSchedule
	if e == nil && d["operation"] != "retain" {
		drift, e = newDriftSchedule(s.Reconciliation.DriftCheckInterval, s.Reconciliation.DriftCheckSchedule)
	}
	if e == nil && deleting && status["deletionIntent"] != nil {
		// A geração acompanha os controles operacionais, como suspend.
		// Compare todo o alvo congelado antes de atualizar a geração para o claim.
		frozen := copyMap(obj(status["deletionIntent"]))
		frozen["generation"] = d["generation"]
		if !equal(frozen, d) {
			e = fmt.Errorf("intenção de exclusão diverge do snapshot")
		}
	}
	active := len(run) > 0 && attemptEnd(run) == ""
	desiredRef := ""
	if s.WorkflowRef != nil {
		desiredRef = s.WorkflowRef.Name
	}
	desiredName, desiredEngine, desiredErr := r.resolveStackEngine(ctx, desiredRef, o.GetNamespace())
	if r.Platform.OutputContracts.Enabled || r.Checks != nil || obj(status["check"])["phase"] == "Reserved" {
		if handled, res, err := r.reconcileCheckState(ctx, o, status, run, d, desiredName, desiredEngine, desiredErr, e); handled {
			return res, err
		}
	}
	// Retain removes only the finalizer; it does not require an executor.
	if !active && e == nil && d["operation"] != string(execengine.Retain) && desiredErr != nil {
		return done(r.report(ctx, o, "ReconcileBlocked", "UnknownWorkflow", "Integração solicitada não cadastrada ou inválida.", M{}))
	}
	engine := desiredEngine
	selectedName := desiredName
	requiresAuthorization := true
	if active {
		selectedName = str(run["workflowRef"])
		if selectedName == "" {
			selectedName = str(obj(obj(run["intent"])["workflowRef"])["name"])
		}
		// Legacy attempts without an alias can only use the current default
		// and must still match their persisted integration snapshot.
		var selectionErr error
		if snapshot := obj(run["integration"]); snapshot["registration"] != nil {
			engine, selectionErr = r.RestoreNative(ctx, selectedName, o.GetNamespace(), snapshot)
		} else {
			selectedName, engine, selectionErr = r.resolveStackEngine(ctx, selectedName, o.GetNamespace())
		}
		if selectionErr != nil {
			return done(r.report(ctx, o, "ReconcileBlocked", "IntegrationChanged", "Integração da tentativa indisponível; restaurar configuração anterior.", M{}))
		}
		requiresAuthorization = authorizationRequired(engine.Snapshot())
	}
	applying := claim == claimAccepted
	// Without the handshake there is no reliable apply-start boundary.
	// Never terminate an existing execution solely because the intent changed.
	canCancel := requiresAuthorization && !applying
	var request execengine.Request
	var w *execengine.Run
	if active {
		if saved := obj(run["integration"]); len(saved) > 0 && !equal(saved, engine.Snapshot()) {
			return done(r.report(ctx, o, "ReconcileBlocked", "IntegrationChanged", "Contrato alterado durante execução; restaurar configuração anterior.", M{}))
		}
		if periodic(run) && len(r.Windows.scoped(o.GetNamespace())) > 0 && !yes(engine.Snapshot()["controllerClaim"]) && !applying {
			delete(run, "authorization")
			return done(r.report(ctx, o, "ReconcileBlocked", "WindowHandshakeRequired", "Drain legacy attempts before enabling windows.", M{"execution": run}))
		}
		var err error
		request, err = reservationRequest(o, run)
		if err == errRequestTooLarge && canCancel {
			safe, readErr := r.unsubmittedOversize(ctx, o, run)
			if readErr != nil {
				return done(readErr)
			}
			if safe {
				// Keep sequence and receipt correlation. Nothing was submitted:
				// never manufacture a native finish or acknowledge a new slot.
				run["phase"], run["result"], run["reason"] = string(execengine.Blocked), "ReconcileBlocked", tooLarge
				run["observationEndedAt"] = r.stamp()
				return again(r.report(ctx, o, "ReconcileBlocked", tooLarge, envelopeMessage(err), M{"execution": run}))
			}
			// Preserve the uncertainty even if evidence later disappears.
			run["invalidExecution"] = true
		}
		if err != nil {
			if canCancel {
				delete(run, "authorization")
				delete(run, "grant")
			}
			return done(r.report(ctx, o, "ReconcileBlocked", "InvalidExecution", "Inspect the frozen execution identity.", M{"execution": run}))
		}
		w, err = engine.Get(ctx, request)
		if err != nil {
			return done(err)
		}
		if w == nil && obj(run["integration"])["registration"] != nil && !yes(run["created"]) && str(run["workflowUID"]) == "" {
			// A new submission must still refer to exactly the reserved revision.
			if desiredErr != nil || selectedName != desiredName || !equal(desiredEngine.Snapshot(), engine.Snapshot()) {
				return done(r.report(ctx, o, "ReconcileBlocked", "IntegrationChanged", "Restore the reserved native template before submission.", M{}))
			}
			engine = desiredEngine
		}
		if w != nil && (!w.Valid || (str(run["workflowUID"]) != "" && w.UID != str(run["workflowUID"]))) {
			run["invalidExecution"] = true
			if canCancel {
				delete(run, "authorization")
			}
			return done(r.report(ctx, o, "ReconcileBlocked", "InvalidExecution", "A identidade da execução diverge da solicitação.", M{"execution": run}))
		}
		if w != nil && !w.ContractError && w.Children != nil {
			run["children"] = w.Children
		}
		if w != nil && !w.ContractError && w.Review != nil {
			if run["review"] != nil && !equal(run["review"], w.Review) {
				w.ContractError = true
			} else {
				run["review"] = w.Review
			}
		}
		// An operational reference, not a scheduling or authorization input.
		// Never point an already observed attempt at a replacement object.
		if w != nil && w.UID != "" && str(run["workflowUID"]) == "" {
			run["workflowUID"] = w.UID
		}
	}

	if e != nil {
		if active {
			if w != nil && !w.Phase.Terminal() && canCancel {
				if !yes(run["cancelling"]) {
					run["cancelling"] = true
					delete(run, "authorization")
					return again(r.report(ctx, o, "ReconcileBlocked", "InvalidIntent", e.Error(), M{"execution": run}))
				}
				return done(engine.Cancel(ctx, request))
			}
			// Complete the already reserved identity even if the replacement
			// definition stays invalid. A claimed/non-handshake operation is
			// followed to completion; an unclaimed terminal/missing one closes.
			observed := activeExecution{engine: engine, request: request, workflow: w, applying: applying, requiresAuthorization: requiresAuthorization}
			return r.reconcileActiveExecution(ctx, o, run, observed, attemptConditions{changed: true, suspended: s.Suspend, dependency: "InvalidIntent"})
		}
		return done(r.report(ctx, o, "ReconcileBlocked", "InvalidIntent", e.Error(), M{}))
	}
	if e == nil && deleting && !equal(status["deletionIntent"], d) {
		// Do not freeze an unusable destroy target. Continue observing any
		// active attempt until it drains, including its final source binding.
		var freezeErr error
		if d["operation"] == string(execengine.Destroy) {
			next := scheduledEnvelope(d, status, run, "GitOps", 0, true)
			_, freezeErr = reservationRequest(o, next)
		}
		if freezeErr == nil {
			status = copyMap(status)
			status["deletionIntent"] = d
			o.Object["status"] = status
			return again(r.saveStatus(ctx, o))
		}
		if !active {
			return done(r.report(ctx, o, "ReconcileBlocked", envelopeReason(freezeErr), envelopeMessage(freezeErr), M{}))
		}
	}
	if e == nil && !deleting && !slices.Contains(o.GetFinalizers(), finalizer) {
		o.SetFinalizers(append(o.GetFinalizers(), finalizer))
		return again(r.Update(ctx, o))
	}
	operation := str(d["operation"])
	dependency := ""
	effectiveIntent := d
	// An Apply without outgoing edges or input references can reach only
	// itself. Keep the authoritative LIST (including its RBAC and errors),
	// but avoid decoding the whole fleet for each item on leader startup.
	// Destroy still needs incoming edges, even for a root with no parents.
	if operation != string(execengine.Retain) {
		all := stackList()
		opts := []client.ListOption{client.InNamespace(o.GetNamespace())}
		rootOnly := operation == string(execengine.Apply) && len(s.DependsOn) == 0 && len(s.InputRefs) == 0
		if rootOnly {
			opts = append(opts, client.MatchingFields{"metadata.name": o.GetName()})
		}
		if e := r.listFor(ctx, "reconcile_dependencies", all, opts...); e != nil {
			return done(e)
		}
		// A replacement or concurrent edit could introduce an edge. Retry from
		// a fresh GET before evaluating any side effect on the narrower graph.
		if rootOnly && (len(all.Items) != 1 || all.Items[0].GetUID() != o.GetUID() ||
			all.Items[0].GetResourceVersion() != o.GetResourceVersion()) {
			return again(nil)
		}
		dependency = dependencyReason(all.Items, o, s, operation)
		if len(s.InputRefs) > 0 && dependency == "" && (desiredErr != nil || !yes(desiredEngine.Snapshot()["controllerClaim"]) || !authorizationRequired(desiredEngine.Snapshot())) {
			dependency = "InputRefsRequireControllerClaim"
		} else if len(s.InputRefs) > 0 && operation == "apply" && dependency == "" {
			if candidate, err := materializeInputIntent(o, s, d, all.Items); err != nil {
				dependency = "OutputUnavailable"
			} else {
				effectiveIntent = candidate
				if active && !applying && !frozenReferenceInputsMatch(obj(run["intent"]), effectiveIntent) {
					dependency = "OutputReferenceChanged"
				}
			}
		}
	}
	eligible := dependency == ""
	logger.V(1).Info("dependencies evaluated", "event", "dependency.evaluated", "eligible", eligible, "reason", dependency)
	changed := !sameDefinition(o, d, run) || (desiredErr != nil && !(active && obj(run["integration"])["registration"] != nil)) || (str(run["workflowRef"]) != "" && desiredName != str(run["workflowRef"]))
	if !active && !changed && (run["result"] == "Ready" || run["result"] == "RunSucceeded") && len(obj(run["integration"])) > 0 && desiredEngine != nil {
		// A completed stack must converge on a changed registered target.
		// In-flight attempts remain bound to their original snapshot above.
		changed = !equal(run["integration"], desiredEngine.Snapshot())
	}
	if !changed && len(run) > 0 && run["definitionDigest"] == nil {
		// Upgrade in place only when the stored generation and base still match.
		run["definitionDigest"] = execengine.DefinitionDigest(o)
		status["execution"] = run
		return again(r.saveStatus(ctx, o))
	}
	individual := len(obj(run["runRequest"])) > 0
	requestCurrent, requestRetry := true, false
	if individual {
		current, open, err := r.frozenRequestCurrent(ctx, o, run)
		if err != nil {
			return done(err)
		}
		requestCurrent = current
		requestRetry = current && open && r.requestCanRetry(o, run)
		// Garbage collection of an old receipt cannot change desired infrastructure.
		if active {
			changed = changed || !current
		}
	}
	target := desiredExecution{intent: effectiveIntent, engine: desiredEngine, alias: desiredName, drift: drift, retryPolicy: s.Reconciliation.RetryPolicy}
	if !active && desiredErr == nil && e == nil && operation != "retain" {
		c := attemptConditions{changed: changed || !requestCurrent, suspended: s.Suspend, dependency: dependency}
		retry, err := r.delegatedRetry(ctx, o, run, target, c)
		if run["reason"] == "ExecutionFailed" && retry == nil && !equal(run, status["execution"]) {
			if updateErr := r.report(ctx, o, "Failed", "ExecutionFailed", str(run["workflow"]), M{"execution": run}); updateErr != nil {
				return done(updateErr)
			}
			status = obj(o.Object["status"])
		}
		if err != nil {
			return done(err)
		}
		if retry != nil {
			c.manualRetry, c.retry = true, retry
			frozen := obj(run["intent"])
			if len(obj(frozen["inputRefs"])) > 0 && !frozenReferenceInputsMatch(frozen, effectiveIntent) {
				return done(r.report(ctx, o, "ReconcileBlocked", "OutputReferenceChanged", "Retry requires the original output reference snapshot.", M{}))
			}
			target.intent = copyMap(frozen)
			return r.scheduleNextAttempt(ctx, o, status, run, target, c)
		}
	}
	// Never turn an uncertain individual outcome into an automatic base
	// apply. A new definition or an explicit business operation has its own identity.
	if !active && applying && run["reason"] == "OutcomeUncertain" && !changed {
		return done(r.report(ctx, o, "ReconcileBlocked", "OutcomeUncertain", "Inspect the external result before recovery.", M{}))
	}
	if !active && individual && !onDemand(o) && !requestRetry {
		if run["closure"] != "Confirmed" && !changed {
			return done(r.report(ctx, o, "ReconcileBlocked", str(run["reason"]), "Confirm the external outcome before recovery.", M{}))
		}
		changed = changed || !preservesBase(run, applying)
	}
	suspended := s.Suspend
	manualRetry := (!individual || requestRetry) && str(run["workflow"]) != "" && o.GetAnnotations()[retryAnnotation] == run["workflow"]
	if active && (changed || suspended || !eligible) && !canCancel {
		logger.V(1).Info("active execution preserved", "event", "execution.preserved", "workflowRef", selectedName, "workflow", str(run["workflow"]), "authorizationRequired", requiresAuthorization)
	}
	dispatch := attemptConditions{changed: changed, suspended: suspended, dependency: dependency, manualRetry: manualRetry, requestRetry: requestRetry}
	if active {
		observed := activeExecution{engine: engine, request: request, workflow: w, applying: applying, requiresAuthorization: requiresAuthorization}
		return r.reconcileActiveExecution(ctx, o, run, observed, dispatch)
	}
	if handled, result, err := r.reconcileRequestedAttempt(ctx, o, status, run, target, dispatch); handled {
		return result, err
	}
	if requestRetry && !changed {
		target.intent = copyMap(obj(run["intent"]))
	}
	return r.scheduleNextAttempt(ctx, o, status, run, target, dispatch)
}

func resolutionCurrent(run M, w *execengine.Run) bool {
	if w.Resolution != nil {
		seen := obj(run["resolvedSource"])
		if expected := str(run["binding"]); expected != "" && expected != w.Resolution.Binding {
			return false
		}
		if pinned := str(run["pinnedReference"]); pinned != "" && pinned != w.Resolution.Reference {
			return false
		}
		if len(seen) != 0 && (seen["reference"] != w.Resolution.Reference || seen["binding"] != w.Resolution.Binding) {
			return false
		}
	} else if len(obj(run["resolvedSource"])) != 0 {
		return false
	}
	token := str(run["authorization"])
	return token == "" || token == w.Authorization
}

func terminalResult(run M, w *execengine.Run, applying, contractError bool) (string, string, execengine.Phase) {
	switch {
	case contractError || yes(run["invalidContract"]):
		return "ReconcileBlocked", "InvalidExecutionContract", execengine.Blocked
	case yes(run["cancelling"]) || w == nil || (w.Phase == execengine.Cancelled && !applying):
		return "ReconcileBlocked", "Cancelled", execengine.Cancelled
	case w.Phase == execengine.Blocked && !applying:
		return "ReconcileBlocked", "ExecutionBlocked", execengine.Blocked
	case w.Phase == execengine.Succeeded && w.Result != nil:
		switch {
		case w.Result.Outcome == execengine.NoChanges && !applying && obj(run["intent"])["operation"] == string(execengine.Apply):
			return "Ready", "NoChanges", execengine.Succeeded
		case w.Result.Outcome == execengine.Verified && ((authorizationRequired(obj(run["integration"])) && applying && w.Authorization == str(run["authorization"])) || (!authorizationRequired(obj(run["integration"])) && !applying && w.Authorization == "" && w.Resolution != nil)):
			kind := "Ready"
			if obj(run["intent"])["operation"] == string(execengine.Destroy) {
				kind = "Destroyed"
			}
			return kind, "Verified", execengine.Succeeded
		}
		return "ReconcileBlocked", "InvalidExecutionContract", execengine.Blocked
	}
	return "Failed", "ExecutionFailed", execengine.Failed
}

func diagnostics(w *execengine.Run) M {
	output := M{}
	if w == nil {
		return output
	}
	details := M{}
	if w.Progress != nil {
		for k, v := range w.Progress.Details {
			details[k] = v
		}
		if w.Progress.Reason != "" {
			output["reason"] = w.Progress.Reason
		}
		if w.Progress.Message != "" {
			output["message"] = w.Progress.Message
		}
	}
	if w.Result != nil {
		output["outcome"] = string(w.Result.Outcome)
		for k, v := range w.Result.Details {
			details[k] = v
		}
		if w.Result.Reason != "" {
			output["reason"] = w.Result.Reason
		}
		if w.Result.Message != "" {
			output["message"] = w.Result.Message
		}
	}
	// O adapter valida cada envelope. Preferir o diagnóstico terminal se a
	// combinação ultrapassar o limite de campos do status.
	if len(details) > 12 {
		clear(details)
		for k, v := range w.Result.Details {
			details[k] = v
		}
	}
	if len(details) > 0 {
		output["details"] = details
	}
	return output
}

// listFor records only the existing authoritative namespace reads. Caller
// labels are fixed at the call sites and never include object identities.
func (r *Reconciler) listFor(ctx context.Context, operation string, list *unstructured.UnstructuredList, opts ...client.ListOption) error {
	start := time.Now()
	resource := list.GetKind()
	err := r.Reader.List(ctx, list, opts...)
	if r.Observer != nil && r.Observer.Metrics != nil {
		r.Observer.Metrics.ObserveList(operation, resource, len(list.Items), time.Since(start), err)
	}
	return err
}
