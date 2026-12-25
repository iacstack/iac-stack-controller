package argo

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"k8s.io/apimachinery/pkg/runtime"
	"strconv"
	"strings"

	"github.com/go-logr/logr"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/log"
)

type M = execution.Data

const uidLabel = "iacstack.io/stack-uid"
const stackNameKey = "iacstack.io/stack-name"
const stackNamespaceKey = "iacstack.io/stack-namespace"
const workflowLabel = "iacstack.io/workflow"
const workflowLabelValue = "iacstack"

type Adapter struct {
	Client client.Client
	Reader client.Reader
	Config WorkflowConfig
	// Dynamic registrations submit the exact reviewed spec inline. Only its
	// digest is persisted on the stack, never the template body.
	Registration M
	Inline       M
}

var _ execution.Engine = (*Adapter)(nil)

func obj(v any) M      { m, _ := v.(map[string]any); return m }
func str(v any) string { s, _ := v.(string); return s }
func arr(v any) []any  { a, _ := v.([]any); return a }

func (a *Adapter) Validate() error { return a.Config.Validate() }
func (a *Adapter) Snapshot() M {
	snap := a.Config.Snapshot()
	if a.Registration != nil {
		snap["registration"] = a.Registration
	}
	return snap
}

// TemplateDigest discards only empty struct defaults added by the native
// Workflow controller. Never drop empty objects generically: suspend: {} and
// emptyDir: {} carry execution semantics.
func TemplateDigest(spec M) string {
	clean := runtime.DeepCopyJSON(spec)
	empty := func(m M, keys ...string) {
		for _, k := range keys {
			if v := obj(m[k]); v != nil && len(v) == 0 {
				delete(m, k)
			}
		}
	}
	for _, raw := range arr(clean["templates"]) {
		t := obj(raw)
		empty(t, "metadata", "inputs", "outputs")
		c := obj(t["container"])
		if c["name"] == "" {
			delete(c, "name")
		}
		empty(c, "resources")
		for _, group := range arr(t["steps"]) {
			for _, step := range arr(group) {
				empty(obj(step), "arguments")
			}
		}
	}
	for _, claim := range arr(clean["volumeClaimTemplates"]) {
		empty(obj(claim), "status")
	}
	b, _ := json.Marshal(clean)
	return fmt.Sprintf("%x", sha256.Sum256(b))
}

// ForStackNamespace returns a dedicated adapter with a concrete execution binding.
func (a *Adapter) ForStackNamespace(namespace string) (execution.Engine, error) {
	if !a.Config.UsesStackNamespace() {
		return a, nil
	}
	config, err := a.Config.ForStackNamespace(namespace)
	if err != nil {
		return nil, err
	}
	return &Adapter{Client: a.Client, Reader: a.Reader, Config: config}, nil
}

func WorkflowObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(schema.GroupVersionKind{Group: "argoproj.io", Version: "v1alpha1", Kind: "Workflow"})
	return o
}

func (a *Adapter) Raw(ctx context.Context, name string) (*unstructured.Unstructured, error) {
	w := WorkflowObject()
	err := a.Reader.Get(ctx, client.ObjectKey{Namespace: a.Config.Namespace, Name: name}, w)
	if apierrors.IsNotFound(err) {
		return nil, nil
	}
	return w, err
}

func (a *Adapter) body(req execution.Request) (*unstructured.Unstructured, error) {
	intent, err := json.Marshal(req)
	if err != nil {
		return nil, err
	}
	w := WorkflowObject()
	w.SetName(req.Workflow)
	w.SetNamespace(a.Config.Namespace)
	labels := map[string]string{
		workflowLabel:     workflowLabelValue,
		uidLabel:          req.Intent.UID,
		stackNamespaceKey: req.Intent.Namespace,
	}
	if len(req.Intent.Stack) <= 63 {
		labels[stackNameKey] = req.Intent.Stack
	} else {
		w.SetAnnotations(map[string]string{stackNameKey: req.Intent.Stack})
	}
	w.SetLabels(labels)
	w.Object["spec"] = M{
		"serviceAccountName":  a.Config.ServiceAccountName,
		"workflowTemplateRef": M{"name": a.Config.TemplateRef.Name},
		"arguments":           M{"parameters": []any{M{"name": a.Config.Parameters.Input.Intent, "value": string(intent)}}},
	}
	if a.Registration != nil {
		if a.Inline == nil || TemplateDigest(a.Inline) != a.Registration["digest"] {
			return nil, fmt.Errorf("registered template unavailable")
		}
		annotations := w.GetAnnotations()
		if annotations == nil {
			annotations = map[string]string{}
		}
		data, _ := json.Marshal(a.Snapshot())
		annotations["iacstack.io/native-binding"] = string(data)
		w.SetAnnotations(annotations)
		spec := runtime.DeepCopyJSON(a.Inline)
		spec["arguments"] = obj(w.Object["spec"])["arguments"]
		w.Object["spec"] = spec
	}
	return w, nil
}

func (a *Adapter) Create(ctx context.Context, req execution.Request) error {
	w, err := a.body(req)
	if err != nil {
		return err
	}
	err = a.Client.Create(ctx, w)
	if err == nil {
		a.logger(ctx, req).Info("workflow created", "event", "execution.created")
	}
	return err
}

// Matches checks the same execution binding for read-only history discovery.
func (a *Adapter) Matches(w *unstructured.Unstructured, req execution.Request) bool {
	return a.valid(w, req)
}

func (a *Adapter) valid(w *unstructured.Unstructured, req execution.Request) bool {
	labels, spec := w.GetLabels(), obj(w.Object["spec"])
	if w.GetName() != req.Workflow || w.GetNamespace() != a.Config.Namespace ||
		labels[workflowLabel] != workflowLabelValue ||
		labels[uidLabel] != req.Intent.UID || stackName(w) != req.Intent.Stack ||
		(labels[stackNamespaceKey] != "" && labels[stackNamespaceKey] != req.Intent.Namespace) ||
		spec["serviceAccountName"] != a.Config.ServiceAccountName {
		return false
	}
	if a.Registration != nil {
		if len(obj(spec["arguments"])) != 1 || len(arr(obj(spec["arguments"])["parameters"])) != 1 || len(obj(arr(obj(spec["arguments"])["parameters"])[0])) != 2 {
			return false
		}
		original := runtime.DeepCopyJSON(spec)
		if original["shutdown"] == "Terminate" {
			delete(original, "shutdown")
		}
		original["arguments"] = M{"parameters": []any{M{"name": a.Config.Parameters.Input.Intent}}}
		if TemplateDigest(original) != a.Registration["digest"] {
			return false
		}
	} else if obj(spec["workflowTemplateRef"])["name"] != a.Config.TemplateRef.Name ||
		obj(spec["workflowTemplateRef"])["clusterScope"] == true {
		return false
	}
	params := arr(obj(spec["arguments"])["parameters"])
	if len(params) != 1 || obj(params[0])["name"] != a.Config.Parameters.Input.Intent {
		return false
	}
	expected, err := json.Marshal(req)
	return err == nil && str(obj(params[0])["value"]) == string(expected)
}

func (a *Adapter) logger(ctx context.Context, req execution.Request) logr.Logger {
	return log.FromContext(ctx).WithValues("component", "argo-adapter", "workflow", req.Workflow,
		"intentHash", req.IntentHash, "workflowNamespace", a.Config.Namespace,
		"workflowTemplate", a.Config.TemplateRef.Name, "authorizationRequired", a.Config.RequiresAuthorization())
}

func (a *Adapter) Get(ctx context.Context, req execution.Request) (*execution.Run, error) {
	w, err := a.Raw(ctx, req.Workflow)
	if err != nil || w == nil {
		return nil, err
	}
	if !a.valid(w, req) {
		a.logger(ctx, req).V(1).Info("workflow identity invalid", "event", "execution.identity.invalid")
		return &execution.Run{}, nil
	}
	run := observeWithDiagnostic(w, a.Config.Parameters.Output, req, a.Config.RequiresAuthorization(), func(reason, output string) {
		a.logger(ctx, req).V(1).Info("execution contract invalid", "event", "execution.contract.invalid", "reason", reason, "output", output)
	})
	run.UID = string(w.GetUID())
	gate, expected, gateErr := approvalGate(w, a.Config.Parameters.Output.ApprovalRequest, req)
	run.Approval, run.ApprovalExpected = gate, expected
	if gateErr != nil || gate != nil && (a.Config.Contract.ReviewDigest && gate.Preview == nil || gate.Preview != nil && gate.Preview.WorkflowUID != run.UID) {
		run.ContractError = true
	}
	if run.Phase == execution.Failed && !run.ContractError && (req.NativeUID == "" || req.NativeUID == run.UID) {
		run.Failure = failedPod(w)
	}
	return run, nil
}

func failedPod(w *unstructured.Unstructured) *execution.StepFailure {
	var failure *execution.StepFailure
	for id, raw := range obj(obj(w.Object["status"])["nodes"]) {
		node := obj(raw)
		if node["type"] == "Retry" {
			// A failed Pod may be a recovered earlier attempt.
			return nil
		}
		if node["type"] != "Pod" || (node["phase"] != "Failed" && node["phase"] != "Error") {
			continue
		}
		if failure != nil || node["id"] != id {
			return nil // Parallel failures are ambiguous.
		}
		if id != w.GetName() {
			suffix, ok := strings.CutPrefix(id, w.GetName()+"-")
			if _, err := strconv.ParseUint(suffix, 10, 32); !ok || err != nil {
				return nil
			}
		}
		step := str(node["templateName"])
		if ref := str(obj(node["templateRef"])["template"]); ref != "" {
			if step != "" && step != ref {
				return nil
			}
			step = ref
		}
		failure = &execution.StepFailure{FailedStep: step, FailedNodeID: id, FailureWorkflowUID: string(w.GetUID())}
		if !failure.ValidFor(string(w.GetUID())) {
			return nil
		}
		rawCode := str(obj(node["outputs"])["exitCode"])
		if code, err := strconv.ParseInt(rawCode, 10, 64); err == nil && code > 0 && code <= 255 && strconv.FormatInt(code, 10) == rawCode {
			failure.ExitCode = &code
		}
	}
	return failure
}

func (a *Adapter) Cancel(ctx context.Context, req execution.Request) error {
	w, err := a.Raw(ctx, req.Workflow)
	if err != nil || w == nil {
		return err
	}
	if !a.valid(w, req) || (req.NativeUID != "" && req.NativeUID != string(w.GetUID())) {
		return fmt.Errorf("identidade de execução inválida")
	}
	spec := obj(w.Object["spec"])
	if spec["shutdown"] == "Terminate" {
		return nil
	}
	old := w.DeepCopy()
	spec["shutdown"] = "Terminate"
	err = a.Client.Patch(ctx, w, client.MergeFromWithOptions(old, client.MergeFromWithOptimisticLock{}))
	if err == nil {
		a.logger(ctx, req).Info("workflow termination requested", "event", "execution.cancel.requested")
	}
	return err
}

func observe(w *unstructured.Unstructured, names OutputParameters, req execution.Request) *execution.Run {
	return observeWithAuthorization(w, names, req, true)
}

func observeWithAuthorization(w *unstructured.Unstructured, names OutputParameters, req execution.Request, authorizationRequired bool) *execution.Run {
	return observeWithDiagnostic(w, names, req, authorizationRequired, func(string, string) {})
}

func observeWithDiagnostic(w *unstructured.Unstructured, names OutputParameters, req execution.Request, authorizationRequired bool, diagnostic func(string, string)) *execution.Run {
	status := obj(w.Object["status"])
	native := str(status["phase"])
	phase := execution.Running
	terminal := native == "Succeeded" || native == "Failed" || native == "Error"
	if native == "" || native == "Pending" {
		phase = execution.Pending
	}
	out := &execution.Run{Valid: true, Phase: phase}
	invalid := func(reason, output string) *execution.Run {
		diagnostic(reason, output)
		if terminal {
			phase = execution.Blocked
		}
		return &execution.Run{Valid: true, Phase: phase, ContractError: true}
	}
	if native != "" && native != "Pending" && native != "Running" && !terminal {
		return invalid("InvalidNativePhase", "")
	}

	names, err := names.outputNames()
	if err != nil {
		return invalid("InvalidOutputMapping", "")
	}
	outputs := map[string]string{}
	for _, p := range arr(obj(status["outputs"])["parameters"]) {
		param := obj(p)
		key := str(param["name"])
		if key == "" {
			continue
		}
		switch key {
		case names.State, names.Authorization, names.Result, names.ResolvedSource:
			// Terminate can leave the skipped apply output declared without
			// a value. This is never evidence of successful execution.
			if key == names.Result && param["value"] == nil && native == "Failed" && obj(w.Object["spec"])["shutdown"] == "Terminate" {
				continue
			}
			value, ok := param["value"].(string)
			if _, exists := outputs[key]; exists || !ok {
				return invalid("DuplicateOrNonStringOutput", key)
			}
			outputs[key] = value
		}
	}

	if raw := outputs[names.ResolvedSource]; raw != "" {
		var source execution.ResolvedSource
		if !execution.DecodeOutput(raw, &source) || source.Identity != req.Identity ||
			!req.AcceptsResolution(source.Resolution) {
			return invalid("InvalidResolvedSource", names.ResolvedSource)
		}
		out.Resolution = &source.Resolution
	}
	if raw := outputs[names.State]; raw != "" {
		var progress execution.Progress
		if !execution.DecodeOutput(raw, &progress) || progress.Identity != req.Identity ||
			(progress.Phase != execution.Running && progress.Phase != execution.Waiting) ||
			!execution.ValidDiagnostics(progress.Diagnostics) || out.Resolution == nil {
			return invalid("InvalidProgress", names.State)
		}
		out.Progress = &progress
	}
	if raw := outputs[names.Authorization]; raw != "" {
		if !authorizationRequired {
			return invalid("UnexpectedAuthorization", names.Authorization)
		}
		var approval execution.Authorization
		if !execution.DecodeOutput(raw, &approval) || approval.Identity != req.Identity ||
			!execution.ValidOpaque(approval.Token) || out.Resolution == nil {
			return invalid("InvalidAuthorization", names.Authorization)
		}
		out.Authorization = approval.Token
	}
	if raw := outputs[names.Result]; raw != "" {
		var result execution.Result
		if !execution.DecodeOutput(raw, &result) || result.Identity != req.Identity || !execution.ValidDiagnostics(result.Diagnostics) {
			return invalid("InvalidResult", names.Result)
		}
		switch result.Outcome {
		case execution.NoChanges:
			if req.Intent.Operation != execution.Apply || out.Resolution == nil || out.Authorization != "" ||
				(out.Progress != nil && out.Progress.Phase == execution.Waiting) || (terminal && native != "Succeeded") {
				return invalid("InconsistentNoChanges", names.Result)
			}
			if terminal {
				out.Phase = execution.Succeeded
			}
		case execution.Verified:
			if out.Resolution == nil || (authorizationRequired && out.Authorization == "") || (terminal && native != "Succeeded") {
				return invalid("InconsistentVerified", names.Result)
			}
			if terminal {
				out.Phase = execution.Succeeded
			}
		case execution.OutcomeBlocked:
			if out.Authorization != "" {
				return invalid("UnexpectedAuthorization", names.Result)
			}
			if terminal {
				out.Phase = execution.Blocked
			}
		case execution.OutcomeCancelled:
			if terminal {
				out.Phase = execution.Cancelled
			}
		default:
			return invalid("UnknownOutcome", names.Result)
		}
		out.Result = &result
		return out
	}
	switch {
	case native == "Succeeded":
		return invalid("MissingTerminalResult", names.Result)
	case terminal:
		out.Phase = execution.Failed
	case out.Authorization != "":
		out.Phase = execution.AuthorizationRequested
	case out.Progress != nil && out.Progress.Phase == execution.Waiting:
		out.Phase = execution.Waiting
	}
	return out
}
