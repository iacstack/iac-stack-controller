package cli

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"regexp"
	"strings"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/fleet"
	"k8s.io/apimachinery/pkg/util/validation"
)

const requestResource = "iacstackreconcilerequests.iacstack.io"

var errRequestForbidden = errors.New("request read forbidden")

type requestReceipt struct {
	UID        string `json:"uid"`
	Sequence   int64  `json:"sequence"`
	Workflow   string `json:"workflow"`
	AcceptedAt string `json:"acceptedAt"`
}

type requestSlot struct {
	Kind, APIVersion string
	Metadata         struct{ Name, Namespace, UID string }
	Spec             struct {
		StackUID string
		Sequence *int64
	}
}

type attemptRef struct {
	Sequence  int64  `json:"sequence"`
	Namespace string `json:"namespace"`
	Name      string `json:"name"`
	UID       string `json:"uid"`
}

type requestView struct {
	State      string      `json:"state"`
	UID        string      `json:"uid,omitempty"`
	Sequence   *int64      `json:"sequence,omitempty"`
	WaitingFor *attemptRef `json:"waitingFor,omitempty"`
}

type policyView struct {
	Decision  string `json:"decision"`
	Reason    string `json:"reason,omitempty"`
	ReportRef string `json:"reportRef,omitempty"`
}

type stackView struct {
	created, reviewReason                string
	scheduled, finished, lastObservation string
	nativeReference                      bool
	Capabilities                         *capabilityView `json:"capabilities,omitempty"`
	Check                                *checkReceipt   `json:"check,omitempty"`
	fleetRow
	ObservedAt        time.Time       `json:"observedAt"`
	RequestReadStatus string          `json:"requestReadStatus"`
	Request           requestView     `json:"request"`
	Last              *requestReceipt `json:"lastReconcileRequest,omitempty"`
	Execution         struct {
		execution.StepFailure
		Closure            string                 `json:"closure,omitempty"`
		RetryEligible      *bool                  `json:"retryEligible,omitempty"`
		RetryBlockedReason string                 `json:"retryBlockedReason,omitempty"`
		Engine             string                 `json:"engine,omitempty"`
		APIVersion         string                 `json:"apiVersion,omitempty"`
		Kind               string                 `json:"kind,omitempty"`
		Origin             string                 `json:"origin,omitempty"`
		WindowPolicy       string                 `json:"windowPolicy,omitempty"`
		NextAllowedWindow  string                 `json:"nextAllowedWindow,omitempty"`
		Sequence           int64                  `json:"sequence,omitempty"`
		Attempt            *int64                 `json:"attempt,omitempty"`
		Phase              string                 `json:"phase,omitempty"`
		Trigger            string                 `json:"trigger,omitempty"`
		WorkflowUID        string                 `json:"workflowUID,omitempty"`
		ApprovalState      string                 `json:"approvalState,omitempty"`
		Policy             *policyView            `json:"policy,omitempty"`
		RunRequest         *runRequestAttemptView `json:"runRequest,omitempty"`
	} `json:"execution"`
}

var reasonCode = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_.-]{0,63}$`)
var argoNodeSuffix = regexp.MustCompile(`^[0-9]{1,10}$`)

func summarizeStatus(s fleetStack, now time.Time) stackView {
	v := stackView{fleetRow: summarizeFleetStack(s, now), ObservedAt: now.UTC(), Last: s.Status.LastReconcileRequest}
	x := s.Status.Execution
	v.created = s.Metadata.CreationTimestamp
	if s.source != nil {
		v.scheduled, _, _ = unstructured.NestedString(s.source.Object, "status", "execution", "scheduledAt")
		v.finished, _, _ = unstructured.NestedString(s.source.Object, "status", "execution", "finishedAt")
		v.lastObservation, _, _ = unstructured.NestedString(s.source.Object, "status", "driftObservation", "lastObservedAt")
	}
	if s.projected != nil {
		run, _, _ := unstructured.NestedMap(s.projected.Object, "status", "execution")
		v.reviewReason, _ = execution.ReviewBinding(s.projected, run, now)["reason"].(string)
	}
	v.Capabilities, v.Check = s.Status.Capabilities, s.Status.Check
	v.Execution.Sequence, v.Execution.Phase, v.Execution.Trigger = x.Sequence, x.Phase, x.Trigger
	v.nativeReference = x.Integration.Registration != nil
	v.Execution.Closure = x.Closure
	v.Execution.Attempt = x.Attempt
	v.Execution.ApprovalState = x.ApprovalState
	v.Execution.RetryEligible, v.Execution.RetryBlockedReason = x.RetryEligible, x.RetryBlockedReason
	v.Execution.Engine, v.Execution.APIVersion, v.Execution.Kind = x.Integration.Engine, x.Integration.APIVersion, x.Integration.Kind
	// The original Argo snapshot identifies the adapter by templateRef.
	// Keep it readable without rewriting the persisted attempt.
	if x.Integration.Engine == "" && x.Integration.TemplateRef != "" {
		v.Execution.Engine, v.Execution.APIVersion, v.Execution.Kind = "argo", "argoproj.io/v1alpha1", "Workflow"
	}
	v.Execution.Origin, v.Execution.WindowPolicy, v.Execution.NextAllowedWindow = x.Origin, x.WindowPolicy, x.NextAllowedWindow
	if v.Reason == "InvalidExecution" || v.Reason == "ExecutionMissing" ||
		v.Workflow == nil || !execution.ValidOpaque(x.WorkflowUID) || x.Intent.UID != s.Metadata.UID || x.Sequence < 1 {
		return v
	}
	v.Execution.WorkflowUID = x.WorkflowUID
	if x.StepFailure.ValidFor(x.WorkflowUID) && (x.Phase == "Failed" || x.Phase == "Blocked" && x.Reason == "OutcomeUncertain") {
		switch v.Execution.Engine {
		case "argo":
			suffix, found := strings.CutPrefix(x.FailedNodeID, x.Workflow+"-")
			if x.FailedNodeID == x.Workflow || found && argoNodeSuffix.MatchString(suffix) {
				v.Execution.StepFailure = x.StepFailure
			}
		case "tekton":
			if (x.FailedStep == "plan" || x.FailedStep == "apply") && x.Children[x.FailedStep] == x.FailedNodeID {
				v.Execution.StepFailure = x.StepFailure
			}
		}
	}
	// Diagnostics have no top-level identity in v1alpha1. Require an explicit
	// binding before projecting policy details, including on upgraded stacks.
	d := s.Status.Result.Details
	if d.PolicyWorkflowUID == x.WorkflowUID {
		switch decision := fleet.BoundPolicyDecision(d.PolicyDecision, d.PolicyWorkflowUID, x.WorkflowUID); decision {
		case "AutoApply", "RequireApproval", "Deny":
			p := &policyView{Decision: decision}
			if reasonCode.MatchString(s.Status.Result.Reason) {
				p.Reason = s.Status.Result.Reason
			}
			if ref := d.PolicyReportRef; len(validation.IsDNS1123Subdomain(ref)) == 0 {
				p.ReportRef = ref
			}
			v.Execution.Policy = p
		}
	}
	return v
}

// Match pendingReconcileRequest without changing how the controller consumes a slot.
func deriveRequest(s fleetStack, v stackView, slot requestSlot) requestView {
	unknown := requestView{State: "Indeterminate"}
	m := slot.Metadata
	if slot.Kind != "IaCStackReconcileRequest" || slot.APIVersion != s.APIVersion || m.Namespace != s.Metadata.Namespace || m.Name != s.Metadata.Name ||
		!execution.ValidOpaque(m.UID) || slot.Spec.StackUID != s.Metadata.UID || slot.Spec.Sequence == nil || *slot.Spec.Sequence < 0 {
		return unknown
	}
	r := requestView{State: "Pending", UID: m.UID, Sequence: slot.Spec.Sequence}
	if *r.Sequence == 0 {
		r.State = "NotRequested"
		return r
	}
	if last := v.Last; last != nil {
		if !execution.ValidOpaque(last.UID) || last.Sequence < 1 {
			return unknown
		}
		if last.UID == r.UID && last.Sequence > *r.Sequence {
			return unknown
		}
		if last.UID == r.UID && last.Sequence == *r.Sequence {
			r.State = "Accepted"
			return r
		}
	}
	x := s.Status.Execution
	if x.FinishedAt == "" && (x.Workflow != "" || x.Sequence != 0 || x.Phase != "" || x.WorkflowUID != "") {
		// OnDemand and its receipt are reserved in one status update.
		if v.Execution.WorkflowUID == "" || (x.Trigger == "OnDemand" && (v.Last == nil || v.Last.Workflow != x.Workflow)) {
			return unknown
		}
		switch x.Phase {
		case "Pending", "Running", "Waiting", "AuthorizationRequested", "Applying":
			r.State = "WaitingForExecution"
			r.WaitingFor = &attemptRef{x.Sequence, v.Workflow.Namespace, v.Workflow.Name, x.WorkflowUID}
			return r
		default:
			return unknown
		}
	}
	if v.ConditionCurrent != nil && *v.ConditionCurrent && v.Condition == "ReconcilePending" {
		switch v.Reason {
		case "Suspended":
			r.State = "Suspended"
		case "DependencyBlocked", "DependencyCycle":
			r.State = "WaitingForDependencies"
		}
	}
	return r
}

func readStackStatus(ctx context.Context, opt operatorOptions, kube kubeCall, now time.Time) (stackView, string, error) {
	raw, slotErr := captureKube(ctx, kube, "-n", opt.namespace, "get", requestResource, opt.stack, "--ignore-not-found", "-o", "json")
	data, err := captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstacks.iacstack.io", opt.stack, "-o", "json")
	if err != nil {
		return stackView{}, "", errors.New("could not read IaCStack")
	}
	var s fleetStack
	if json.Unmarshal(data, &s) != nil || s.Kind != "IaCStack" || (s.APIVersion != "iacstack.io/v1alpha1" && s.APIVersion != "iacstack.io/v1beta1") ||
		s.Metadata.Namespace != opt.namespace || s.Metadata.Name != opt.stack || !execution.ValidOpaque(s.Metadata.UID) {
		return stackView{}, "", errors.New("unexpected IaCStack identity")
	}
	v := summarizeStatus(s, now)
	projectIndividualRequestBinding(data, s, &v)
	var slot requestSlot
	switch {
	case errors.Is(slotErr, errRequestForbidden):
		v.RequestReadStatus, v.Request.State = "Forbidden", "Forbidden"
	case slotErr == nil && len(raw) == 0:
		v.RequestReadStatus, v.Request.State = "NotFound", "NotFound"
	case slotErr != nil || json.Unmarshal(raw, &slot) != nil:
		v.RequestReadStatus, v.Request.State = "Error", "Indeterminate"
	default:
		v.RequestReadStatus = "Found"
		v.Request = deriveRequest(s, v, slot)
	}
	return v, s.Metadata.UID, nil
}

func runStackStatus(ctx context.Context, opt operatorOptions, kube kubeCall, out io.Writer, now time.Time) error {
	v, uid, err := readStackStatus(ctx, opt, kube, now)
	if err != nil {
		return err
	}
	// Two resources cannot be read atomically. Never carry a blocker across
	// a change of stack, request or execution. A newer receipt wins.
	if v.Request.State == "Indeterminate" || v.Request.WaitingFor != nil {
		prev := v.Request
		next, nextUID, err := readStackStatus(ctx, opt, kube, now)
		if err != nil {
			return err
		}
		v = next
		r := v.Request
		if uid != nextUID || (r.WaitingFor != nil && (prev.WaitingFor == nil ||
			prev.UID != r.UID || *prev.Sequence != *r.Sequence || *prev.WaitingFor != *r.WaitingFor)) {
			v.Request = requestView{State: "Indeterminate"}
		}
	}
	if opt.output == "json" {
		return json.NewEncoder(out).Encode(v)
	}
	if opt.action == "describe" {
		return describeStatus(out, v)
	}
	if !opt.legacy && opt.output != "table" {
		return compactStatus(out, v)
	}
	return printStackStatus(out, v)
}

func printStackStatus(out io.Writer, v stackView) error {
	var table strings.Builder
	line := func(k, val string) {
		if val == "" {
			val = "-"
		}
		fmt.Fprintf(&table, "%-20s %s\n", k, terminalCell(val))
	}
	statusFields(v, line)
	_, err := io.WriteString(out, table.String())
	return err
}
func statusFields(v stackView, line func(string, string)) {
	line("STACK", v.Namespace+"/"+v.Name)
	line("STATE", v.State)
	line("EXECUTION", v.executionDisplay)
	line("DRIFT", v.driftDisplay)
	if v.ReviewState != "" {
		line("REVIEW BINDING", v.ReviewState)
	}
	if caps := v.Capabilities; caps != nil {
		if v.nativeReference {
			line("WORKFLOW_REF", caps.Alias)
		} else {
			line("ALIAS", caps.Alias)
		}
		line("CLAIM_PROTOCOL", caps.ClaimProtocol)
		if caps.Check != nil {
			line("READ_ONLY_CHECK", fmt.Sprint(*caps.Check))
		}
	}
	if check := v.Check; check != nil {
		line("CHECK", check.Name+" "+check.Phase+" "+check.Reason)
	}
	line("REASON", v.Reason)
	if v.Request.State != "NotFound" {
		line("DERIVED_REQUEST", v.Request.State)
	}
	if v.Request.Sequence != nil {
		line("REQUEST_UID", v.Request.UID)
		line("REQUEST_SEQUENCE", fmt.Sprint(*v.Request.Sequence))
	}
	if a := v.Request.WaitingFor; a != nil {
		line("WAITING_FOR", fmt.Sprintf("%s/%s (execution %d, UID %s)", a.Namespace, a.Name, a.Sequence, a.UID))
	}
	if l := v.Last; l != nil {
		line("LAST_ACCEPTED", fmt.Sprintf("%s #%d -> %s", l.UID, l.Sequence, l.Workflow))
	}
	if w := v.Workflow; w != nil {
		line("WORKFLOW", w.Namespace+"/"+w.Name)
		line("WORKFLOW_UID", v.Execution.WorkflowUID)
		if v.Execution.Closure != "" {
			line("CLOSURE", v.Execution.Closure)
		}
		if v.Execution.RetryEligible != nil {
			line("RETRY_ELIGIBLE", fmt.Sprint(*v.Execution.RetryEligible))
		}
		if v.Execution.RetryBlockedReason != "" {
			line("RETRY_BLOCKED_REASON", v.Execution.RetryBlockedReason)
		}
		if v.Execution.Engine != "" {
			line("ENGINE", v.Execution.Engine)
		}
		if v.Execution.Origin != "" {
			line("ORIGIN", v.Execution.Origin)
		}
		if v.Execution.WindowPolicy != "" {
			line("WINDOW_POLICY", v.Execution.WindowPolicy)
		}
		if v.Execution.NextAllowedWindow != "" {
			line("NEXT_WINDOW_UTC", v.Execution.NextAllowedWindow)
		}
	}
	if v.Execution.Sequence > 0 {
		line("EXECUTION_SEQUENCE", fmt.Sprint(v.Execution.Sequence))
	}
	if v.Execution.Attempt != nil {
		line("ATTEMPT", fmt.Sprint(*v.Execution.Attempt))
	}
	line("EXECUTION_PHASE", v.Execution.Phase)
	line("TRIGGER", v.Execution.Trigger)
	if r := v.Execution.RunRequest; r != nil {
		line("RUN_REQUEST", r.Namespace+"/"+r.Name)
		line("RUN_REQUEST_UID", r.UID)
	}
	line("APPROVAL", v.Execution.ApprovalState)
	if v.Execution.FailedStep != "" {
		line("FAILED_STEP", v.Execution.FailedStep)
		line("FAILED_NODE_ID", v.Execution.FailedNodeID)
		if v.Execution.ExitCode != nil {
			line("EXIT_CODE", fmt.Sprint(*v.Execution.ExitCode))
			line("FAILURE_SUMMARY", fmt.Sprintf("%s exited with code %d", v.Execution.FailedStep, *v.Execution.ExitCode))
		}
		line("NEXT_ACTION", fmt.Sprintf("kubectl iacstack logs %s -n %s --node %s", v.Name, v.Namespace, v.Execution.FailedNodeID))
	} else if v.Summary["nextAction"] == "Review plan" && v.Workflow != nil && v.Execution.WorkflowUID != "" && v.State == "approval" && v.ConditionCurrent != nil && *v.ConditionCurrent && v.Execution.ApprovalState == "Pending" && v.Execution.Phase == "Waiting" && v.Capabilities != nil && v.Capabilities.ManagedApproval != nil && *v.Capabilities.ManagedApproval {
		line("NEXT_ACTION", fmt.Sprintf("kubectl iacstack plan %s -n %s", v.Name, v.Namespace))
	} else if v.Workflow != nil && v.Execution.WorkflowUID != "" && (v.State == "failed" || v.Execution.Phase == "Failed") {
		line("NEXT_ACTION", fmt.Sprintf("kubectl iacstack steps %s -n %s", v.Name, v.Namespace))
	}
	if p := v.Execution.Policy; p != nil {
		line("EXECUTION_POLICY", p.Decision)
		line("POLICY_REASON", p.Reason)
		line("POLICY_REPORT", p.ReportRef)
	}
}
