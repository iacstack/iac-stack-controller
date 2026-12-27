// Package execution define a comunicação interna entre reconciliação e execução.
package execution

import (
	"context"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/util/validation"
)

type Data = map[string]any

// RunRequestBinding identifies an individually admitted operation. It does not
// grant authorization; the effective intent, workflow and claim still bind it.
type RunRequestBinding struct {
	Name           string `json:"name"`
	UID            string `json:"uid"`
	BaseIntentHash string `json:"baseIntentHash"`
	OverridesHash  string `json:"overridesHash"`
}

type Intent struct {
	RunRequest         *RunRequestBinding             `json:"runRequest,omitempty"`
	Stack              string                         `json:"stack"`
	Namespace          string                         `json:"namespace"`
	UID                string                         `json:"uid"`
	Generation         int64                          `json:"generation"`
	RevisionAnnotation string                         `json:"revisionAnnotation"`
	Deleting           bool                           `json:"deleting"`
	WorkflowRef        *api.WorkflowRef               `json:"workflowRef,omitempty"`
	SourceRef          api.SourceRef                  `json:"sourceRef"`
	Inputs             map[string]any                 `json:"inputs"`
	Outputs            []string                       `json:"outputs,omitempty"`
	InputRefs          map[string]api.OutputReference `json:"inputRefs,omitempty"`
	InputRefProvenance map[string]any                 `json:"inputRefProvenance,omitempty"`
	ExecutionData      []string                       `json:"executionData,omitempty"`
	Operation          Operation                      `json:"operation"`
}

type Operation string

const (
	Apply   Operation = "apply"
	Destroy Operation = "destroy"
	Retain  Operation = "retain"
)

type Identity struct {
	Workflow   string `json:"workflow"`
	IntentHash string `json:"intentHash"`
}

type Request struct {
	NativeUID string `json:"-"`
	Children  Data   `json:"-"`
	Identity
	Intent          Intent `json:"intent"`
	PinnedReference string `json:"pinnedReference,omitempty"`
	Binding         string `json:"binding,omitempty"`
}

type Resolution struct {
	Reference string `json:"reference"`
	Binding   string `json:"binding"`
}

type Phase string

const (
	Pending                Phase = "Pending"
	Running                Phase = "Running"
	Waiting                Phase = "Waiting"
	AuthorizationRequested Phase = "AuthorizationRequested"
	Applying               Phase = "Applying"
	Succeeded              Phase = "Succeeded"
	Failed                 Phase = "Failed"
	Blocked                Phase = "Blocked"
	Cancelled              Phase = "Cancelled"
)

func (p Phase) Terminal() bool {
	return p == Succeeded || p == Failed || p == Blocked || p == Cancelled
}

type Outcome string

const (
	NoChanges        Outcome = "NoChanges"
	Verified         Outcome = "Verified"
	OutcomeBlocked   Outcome = "Blocked"
	OutcomeCancelled Outcome = "Cancelled"
)

type Diagnostics struct {
	Reason  string            `json:"reason,omitempty"`
	Message string            `json:"message,omitempty"`
	Details map[string]string `json:"details,omitempty"`
}

type Progress struct {
	Identity
	Phase         Phase `json:"phase"`
	DriftDetected bool  `json:"driftDetected,omitempty"`
	Diagnostics
}

type Authorization struct {
	Identity
	Token string `json:"token"`
}

// OutputEvidence is a versioned fingerprint of the public dependency
// contract. Raw outputs and secrets must not cross this boundary.
type OutputEvidence struct {
	Version     string `json:"version"`
	SHA256      string `json:"sha256"`
	WorkflowUID string `json:"workflowUID"`
}

func (o *OutputEvidence) ValidFor(uid string) bool {
	return o != nil && o.Version == "v1" && digest.MatchString(o.SHA256) && ValidOpaque(uid) && o.WorkflowUID == uid
}

type Result struct {
	Outputs       *OutputEvidence       `json:"outputs,omitempty"`
	OutputValues  *OutputValues         `json:"outputValues,omitempty"`
	ExecutionData *ExecutionDataReceipt `json:"executionData,omitempty"`
	Identity
	Outcome Outcome `json:"outcome"`
	Diagnostics
}

type ResolvedSource struct {
	Identity
	Resolution
}

// StepFailure carries only bounded native evidence. Display names, messages,
// arguments and log content can contain inputs and must stay on the engine.
type StepFailure struct {
	FailedStep         string `json:"failedStep,omitempty"`
	FailedNodeID       string `json:"failedNodeID,omitempty"`
	FailureWorkflowUID string `json:"failureWorkflowUID,omitempty"`
	ExitCode           *int64 `json:"exitCode,omitempty"`
}

func (f StepFailure) ValidFor(uid string) bool {
	switch f.FailedStep {
	case "checkout", "validate", "plan", "review", "announce", "policy", "observe",
		"governance-review", "progress", "authorize", "apply", "verify":
	default:
		return false
	}
	return ValidOpaque(uid) && f.FailureWorkflowUID == uid &&
		len(validation.IsDNS1123Subdomain(f.FailedNodeID)) == 0 &&
		(f.ExitCode == nil || *f.ExitCode > 0 && *f.ExitCode <= 255)
}

// Run é a observação do adapter. A fase Applying só é registrada a partir do claim na API.
type Run struct {
	Children Data
	Review   Data
	Failure  *StepFailure
	// UID identifies the concrete executor object after the adapter verifies its identity.
	UID           string
	Phase         Phase
	Valid         bool
	ContractError bool
	Resolution    *Resolution
	Authorization string
	// GrantDeadline bounds new claims only. A claimed operation must still be observed to closure.
	GrantDeadline    time.Time
	Approval         *ApprovalGate
	ApprovalExpected bool
	Progress         *Progress
	Result           *Result
}

type Engine interface {
	Snapshot() Data
	Validate() error
	Create(context.Context, Request) error
	Get(context.Context, Request) (*Run, error)
	Cancel(context.Context, Request) error
}
