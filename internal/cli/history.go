package cli

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"reflect"
	"regexp"
	"sort"
	"strconv"
	"strings"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// A retained execution is evidence from the engine, not a reconstructed
// IaCStack status or an authorization. Never serialize the embedded intent.
type retainedAttempt struct {
	attemptRef
	NativeState string                       `json:"nativeState"`
	Operation   execution.Operation          `json:"operation"`
	RunRequest  *execution.RunRequestBinding `json:"runRequest,omitempty"`
}

type retainedHistory struct {
	Stack              string            `json:"stack"`
	Namespace          string            `json:"namespace"`
	StackUID           string            `json:"stackUID"`
	Engine             string            `json:"engine"`
	ExecutionNamespace string            `json:"executionNamespace"`
	LatestSequence     int64             `json:"latestSequence"`
	Items              []retainedAttempt `json:"items"`
}

type historyAdapter interface {
	Get(context.Context, execution.Request) (*execution.Run, error)
	Matches(*unstructured.Unstructured, execution.Request) bool
}

// CheckRequests share the stack label but never reserve an execution sequence.
var checkObjectName = regexp.MustCompile("^check-[a-f0-9]{40}$")

var errHistoryIdentity = errors.New("retained execution identity mismatch or ambiguous sequence")
var errHistoryMissing = errors.New("sequence unavailable in this execution binding; check engine retention, binding changes and permissions")

// The native adapters only need GET for a single attempt and its children.
// Do not allow a child reference to select another namespace, API or kind.
type historyReader struct {
	ns   string
	kube kubeCall
}

func (r historyReader) List(context.Context, client.ObjectList, ...client.ListOption) error {
	return errHistoryIdentity
}

func (r historyReader) Get(ctx context.Context, key client.ObjectKey, o client.Object, _ ...client.GetOption) error {
	obj, ok := o.(*unstructured.Unstructured)
	if !ok || key.Namespace != r.ns || len(validation.IsDNS1123Subdomain(key.Name)) != 0 {
		return errHistoryIdentity
	}
	gvk := obj.GroupVersionKind()
	resource := ""
	switch gvk.Kind {
	case "Workflow":
		resource = "workflows.argoproj.io"
	case "PipelineRun", "TaskRun", "CustomRun":
		resource = strings.ToLower(gvk.Kind) + "s.tekton.dev"
	default:
		return errHistoryIdentity
	}
	raw, err := captureKube(ctx, r.kube, "-n", r.ns, "get", resource, key.Name, "-o", "json")
	if err != nil {
		return fmt.Errorf("could not read retained %s; check get permission and retention", gvk.Kind)
	}
	if obj.UnmarshalJSON(raw) != nil || obj.GroupVersionKind() != gvk || obj.GetNamespace() != r.ns || obj.GetName() != key.Name || !execution.ValidOpaque(string(obj.GetUID())) || !obj.GetDeletionTimestamp().IsZero() {
		return errHistoryIdentity
	}
	return nil
}

func historyBinding(s operatorStack, kube kubeCall) (historyAdapter, string, error) {
	b := s.Status.Execution.Integration
	r := historyReader{b.Namespace, kube}
	if len(validation.IsDNS1123Label(b.Namespace)) != 0 || len(validation.IsDNS1123Subdomain(b.ServiceAccountName)) != 0 || s.Status.Execution.Sequence < 1 {
		return nil, "", errHistoryMissing
	}
	if b.Registration != nil {
		template, _ := b.Registration["templateUID"].(string)
		account, _ := b.Registration["accountUID"].(string)
		hash, _ := b.Registration["digest"].(string)
		_, err := hex.DecodeString(hash)
		if !execution.ValidOpaque(template) || !execution.ValidOpaque(account) || len(hash) != 64 || err != nil ||
			b.Registration["stackNamespace"] != s.Metadata.Namespace || !b.ControllerClaim || !b.ReviewDigest ||
			(b.Engine == "tekton" && hash != b.SHA256) {
			return nil, "", errHistoryIdentity
		}
	}
	switch b.Engine {
	case "tekton":
		if b.Kind != "PipelineRun" || b.APIVersion != "tekton.dev/v1" {
			break
		}
		cfg := tekton.Config{Namespace: b.Namespace, Account: b.ServiceAccountName, Pipeline: tekton.PipelineRef{Name: b.PipelineRef, SHA256: b.SHA256}, ReviewDigest: b.ReviewDigest}
		if cfg.Validate() != nil {
			break
		}
		return &tekton.Adapter{Reader: r, Config: cfg, Registration: b.Registration}, "tekton", nil
	case "", "argo":
		if (b.Kind != "" || b.APIVersion != "") && (b.Kind != "Workflow" || b.APIVersion != "argoproj.io/v1alpha1") {
			break
		}
		if len(validation.IsDNS1123Subdomain(b.TemplateRef)) != 0 || b.Intent == "" {
			break
		}
		cfg := argo.WorkflowConfig{Namespace: b.Namespace, ServiceAccountName: b.ServiceAccountName, TemplateRef: argo.TemplateRef{Name: b.TemplateRef},
			Contract:   argo.ContractConfig{ControllerClaim: b.ControllerClaim, Authorization: b.AuthorizationRequired, ReviewDigest: b.ReviewDigest},
			Parameters: argo.Parameters{Input: argo.InputParameters{Intent: b.Intent}, Output: argo.OutputParameters{State: b.State, Authorization: b.Authorization, Result: b.Result, ResolvedSource: b.ResolvedSource, ApprovalRequest: b.ApprovalRequest}}}
		if cfg.Validate() != nil {
			break
		}
		return &argo.Adapter{Reader: r, Config: cfg, Registration: b.Registration}, "argo", nil
	}
	return nil, "", errHistoryIdentity
}

func retainedRequest(o *unstructured.Unstructured, engine string, s operatorStack) (execution.Request, int64, error) {
	x := s.Status.Execution
	path := []string{"spec", "arguments", "parameters"}
	version, kind := "argoproj.io/v1alpha1", "Workflow"
	if engine == "tekton" {
		path = []string{"spec", "params"}
		version, kind = "tekton.dev/v1", "PipelineRun"
	} else if o.GetLabels()["iacstack.io/stack-namespace"] != s.Metadata.Namespace {
		return execution.Request{}, 0, errHistoryIdentity
	}
	if o.GetNamespace() != x.Integration.Namespace || o.GetAPIVersion() != version || o.GetKind() != kind || !o.GetDeletionTimestamp().IsZero() || !execution.ValidOpaque(string(o.GetUID())) {
		return execution.Request{}, 0, errHistoryIdentity
	}
	name := o.GetName()
	seq, err := strconv.ParseInt(name[strings.LastIndexByte(name, '-')+1:], 10, 64)
	if err != nil || seq < 1 || seq > x.Sequence {
		return execution.Request{}, 0, errHistoryIdentity
	}
	params, _, _ := unstructured.NestedSlice(o.Object, path...)
	if len(params) != 1 {
		return execution.Request{}, 0, errHistoryIdentity
	}
	p, _ := params[0].(map[string]any)
	wire, _ := p["value"].(string)
	req, err := execution.DecodeRequest([]byte(wire), name)
	if err != nil || req.Intent.UID != s.Metadata.UID || req.Intent.Namespace != s.Metadata.Namespace || req.Intent.Stack != s.Metadata.Name {
		return execution.Request{}, 0, errHistoryIdentity
	}
	intent, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)
	if err != nil || execution.AttemptIdentity(intent, seq) != req.Identity {
		return execution.Request{}, 0, errHistoryIdentity
	}
	req.NativeUID = string(o.GetUID())
	if seq == x.Sequence {
		if name != x.Workflow || x.WorkflowUID != req.NativeUID || x.IntentHash != req.IntentHash {
			return execution.Request{}, 0, errHistoryIdentity
		}
		req.Children = execution.Data{}
		for k, v := range x.Children {
			req.Children[k] = v
		}
	}
	return req, seq, nil
}

func retainedState(o *unstructured.Unstructured, engine string) string {
	if engine == "tekton" {
		switch tekton.State(o) {
		case "True":
			return "Succeeded"
		case "False":
			return "Failed"
		default:
			return "Unknown"
		}
	}
	state, _, _ := unstructured.NestedString(o.Object, "status", "phase")
	switch state {
	case "Pending", "Running", "Succeeded", "Failed", "Error":
		return state
	}
	return "Unknown"
}

func nativeNameMatches(b operatorBinding, r execution.Request) bool {
	if b.Registration == nil {
		return true
	}
	name := b.TemplateRef
	if b.Engine == "tekton" {
		name = b.PipelineRef
	}
	return r.Intent.WorkflowRef != nil && r.Intent.WorkflowRef.Name == name
}

// For opt-in native definitions, validate the frozen inline spec, not a
// possibly edited live template. Do not require list access for current reads.
func verifyNativeBinding(s operatorStack, kube kubeCall, o *unstructured.Unstructured) error {
	a, engine, err := historyBinding(s, kube)
	if err != nil {
		return err
	}
	req, seq, err := retainedRequest(o, engine, s)
	if err != nil || seq != s.Status.Execution.Sequence || !nativeNameMatches(s.Status.Execution.Integration, req) || !a.Matches(o, req) {
		return errHistoryIdentity
	}
	return nil
}

// A dynamic alias can change while its previous execution is still retained.
// A hint cannot redirect discovery to another namespace or engine. The adapter
// must still match the actual inline definition and full request.
func retainedBinding(s operatorStack, o *unstructured.Unstructured, engine string, seq int64) (operatorStack, error) {
	if seq == s.Status.Execution.Sequence {
		return s, nil
	}
	hint := o.GetAnnotations()["iacstack.io/native-binding"]
	if hint == "" {
		return s, nil
	}
	var b operatorBinding
	if len(hint) > 16384 || json.Unmarshal([]byte(hint), &b) != nil || b.Namespace != s.Status.Execution.Integration.Namespace ||
		b.Registration == nil || (engine == "argo" && b.Engine != "" && b.Engine != "argo") || (engine == "tekton" && b.Engine != "tekton") {
		return s, errHistoryIdentity
	}
	s.Status.Execution.Integration = b
	return s, nil
}

func readHistory(ctx context.Context, opt operatorOptions, s operatorStack, kube kubeCall, fetch artifactCall, out io.Writer) error {
	_, engine, err := historyBinding(s, kube)
	if err != nil {
		return err
	}
	x, m := s.Status.Execution, s.Metadata
	h := retainedHistory{Stack: m.Name, Namespace: m.Namespace, StackUID: m.UID, Engine: engine, ExecutionNamespace: x.Integration.Namespace, LatestSequence: x.Sequence, Items: []retainedAttempt{}}
	args := []string{"-n", h.ExecutionNamespace, "get"}
	if engine == "argo" {
		if len(validation.IsValidLabelValue(m.UID)) != 0 {
			return errHistoryIdentity
		}
		args = append(args, "workflows.argoproj.io", "-l", "iacstack.io/stack-uid="+m.UID)
	} else {
		// Tekton records the UID as an annotation, not a selectable label.
		args = append(args, "pipelineruns.tekton.dev")
	}
	raw, err := captureKube(ctx, kube, append(args, "-o", "json")...)
	if err != nil {
		return errors.New("cannot list retained executions; check list permission in the execution namespace")
	}
	var list struct {
		Kind     string
		Metadata struct{ Continue string }
		Items    []unstructured.Unstructured
	}
	if json.Unmarshal(raw, &list) != nil || (list.Kind != "List" && list.Kind != "WorkflowList" && list.Kind != "PipelineRunList") || list.Metadata.Continue != "" || list.Items == nil {
		return errors.New("invalid or incomplete engine list")
	}
	seenSeq := map[int64]bool{}
	seenUID := map[string]bool{}
	var selected operatorStack
	var req execution.Request
	var adapter historyAdapter
	for i := range list.Items {
		o := &list.Items[i]
		if engine == "tekton" && o.GetAnnotations()["iacstack.io/uid"] != m.UID {
			continue
		}
		if engine == "argo" && o.GetLabels()["iacstack.io/stack-uid"] != m.UID {
			continue
		}
		if checkObjectName.MatchString(o.GetName()) && execution.ValidOpaque(o.GetAnnotations()["iacstack.io/check-uid"]) {
			continue
		}
		r, seq, e := retainedRequest(o, engine, s)
		if e != nil || seenSeq[seq] || seenUID[r.NativeUID] {
			return errHistoryIdentity
		}
		seenSeq[seq], seenUID[r.NativeUID] = true, true
		bound, e := retainedBinding(s, o, engine, seq)
		if e != nil {
			return e
		}
		a, boundEngine, e := historyBinding(bound, kube)
		if e != nil || boundEngine != engine || !nativeNameMatches(bound.Status.Execution.Integration, r) || !a.Matches(o, r) {
			return errHistoryIdentity
		}
		if opt.sequence != 0 && seq != opt.sequence {
			continue
		}
		selected, req, adapter = bound, r, a
		h.Items = append(h.Items, retainedAttempt{attemptRef: attemptRef{Sequence: seq, Namespace: h.ExecutionNamespace, Name: r.Workflow, UID: r.NativeUID}, Operation: r.Intent.Operation, NativeState: retainedState(o, engine), RunRequest: r.Intent.RunRequest})
	}
	if opt.sequence != 0 && len(h.Items) == 0 {
		return errHistoryMissing
	}
	// Reject deletion/recreation and binding changes during discovery.
	current, err := captureKube(ctx, kube, "-n", m.Namespace, "get", "iacstacks.iacstack.io", m.Name, "-o", "json")
	if err != nil {
		return errors.New("cannot recheck stack identity")
	}
	var latest operatorStack
	if json.Unmarshal(current, &latest) != nil || latest.Metadata.UID != m.UID || latest.Metadata.Name != m.Name || latest.Metadata.Namespace != m.Namespace || latest.Kind != s.Kind || latest.APIVersion != s.APIVersion || latest.Status.Execution.Sequence != x.Sequence || latest.Status.Execution.WorkflowUID != x.WorkflowUID || !reflect.DeepEqual(latest.Status.Execution.Integration, x.Integration) || latest.Status.Execution.Workflow != x.Workflow || latest.Status.Execution.IntentHash != x.IntentHash {
		return errHistoryIdentity
	}
	if opt.action == "history" || opt.action == "status" {
		sort.Slice(h.Items, func(i, j int) bool { return h.Items[i].Sequence > h.Items[j].Sequence })
		if opt.output == "json" {
			return json.NewEncoder(out).Encode(h)
		}
		fmt.Fprintf(out, "STACK\t%s/%s\tUID\t%s\tENGINE\t%s\tNAMESPACE\t%s\tLATEST_SEQUENCE\t%d\n", m.Namespace, m.Name, m.UID, h.Engine, h.ExecutionNamespace, h.LatestSequence)
		fmt.Fprintln(out, "SEQUENCE\tNATIVE_STATE\tOPERATION\tNAME\tUID\tRUN_REQUEST")
		for _, row := range h.Items {
			ticket := "-"
			if row.RunRequest != nil {
				ticket = row.RunRequest.Name
			}
			fmt.Fprintf(out, "%d\t%s\t%s\t%s\t%s\t%s\n", row.Sequence, row.NativeState, row.Operation, row.Name, row.UID, ticket)
		}
		if len(h.Items) == 0 {
			fmt.Fprintln(out, "No retained executions in this binding. Check engine retention.")
		}
		return nil
	}
	if opt.action != "logs" && opt.action != "artifacts" && opt.action != "steps" {
		return errHistoryIdentity
	}
	run, err := adapter.Get(ctx, req)
	if err != nil {
		return err
	}
	if run == nil || !run.Valid || run.UID != req.NativeUID {
		return errHistoryIdentity
	}
	// Never carry approval or artifact evidence forward from another execution.
	y := &selected.Status.Execution
	y.Workflow, y.WorkflowUID, y.IntentHash, y.Sequence = req.Workflow, req.NativeUID, req.IntentHash, opt.sequence
	y.Children = map[string]string{}
	for role, v := range run.Children {
		uid, _ := v.(string)
		if !execution.ValidOpaque(uid) {
			return errHistoryIdentity
		}
		y.Children[role] = uid
	}
	y.Approval = execution.ApprovalGate{}
	if run.Approval != nil {
		y.Approval = *run.Approval
	}
	y.Review = reviewRef{}
	if run.Review != nil {
		encoded, _ := json.Marshal(run.Review)
		if json.Unmarshal(encoded, &y.Review) != nil {
			return errHistoryIdentity
		}
	}
	if opt.action == "artifacts" && opt.artifact != "" && (run.ContractError || (y.Integration.ReviewDigest && engine == "argo" && y.Approval.Preview == nil)) {
		return errors.New("retained artifact evidence is incomplete")
	}
	return operateAttempt(ctx, opt, kube, fetch, out, selected, nil)
}
