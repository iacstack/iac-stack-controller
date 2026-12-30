// Package v1alpha1 define a identidade da API. O schema canônico permanece
// no CRD versionado; campos de execução preservam o JSON do runner.
package v1alpha1

import (
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime/schema"
)

const RevisionAnnotation = "iacstack.io/revision"

var GroupVersion = schema.GroupVersion{Group: "iacstack.io", Version: "v1alpha1"}
var StackGVK = GroupVersion.WithKind("IaCStack")
var StackListGVK = GroupVersion.WithKind("IaCStackList")
var RunRequestGVK = GroupVersion.WithKind("IaCStackRunRequest")
var RunRequestListGVK = GroupVersion.WithKind("IaCStackRunRequestList")

type ReconciliationMode string

const (
	ReconciliationContinuous ReconciliationMode = "Continuous"
	ReconciliationOnDemand   ReconciliationMode = "OnDemand"
)

// OverrideRule restricts a named, existing input. The workflow must also verify
// domain ownership; a matching value never grants permission to its target.
type OverrideRule struct {
	Enum      []any  `json:"enum,omitempty"`
	Pattern   string `json:"pattern,omitempty"`
	MaxLength int    `json:"maxLength,omitempty"`
}

type RunRequestStackRef struct {
	Name       string `json:"name"`
	UID        string `json:"uid"`
	Generation int64  `json:"generation"`
	// Omitted means the empty annotation, not any annotation.
	RevisionAnnotation string `json:"revisionAnnotation,omitempty"`
}

type RunRequestSpec struct {
	StackRef         RunRequestStackRef `json:"stackRef"`
	RuntimeOverrides map[string]any     `json:"runtimeOverrides,omitempty"`
}

type RunRequestPhase string

const (
	RunRequestPending                RunRequestPhase = "Pending"
	RunRequestWaitingForDependencies RunRequestPhase = "WaitingForDependencies"
	RunRequestWaitingForExecution    RunRequestPhase = "WaitingForExecution"
	RunRequestAccepted               RunRequestPhase = "Accepted"
	RunRequestRunning                RunRequestPhase = "Running"
	RunRequestSucceeded              RunRequestPhase = "Succeeded"
	RunRequestFailed                 RunRequestPhase = "Failed"
	RunRequestBlocked                RunRequestPhase = "Blocked"
	RunRequestRejected               RunRequestPhase = "Rejected"
	RunRequestCancelled              RunRequestPhase = "Cancelled"
	RunRequestExpired                RunRequestPhase = "Expired"
)

type RunRequestWorkflowRef struct {
	Name      string `json:"name"`
	Namespace string `json:"namespace"`
	UID       string `json:"uid,omitempty"`
}

// RunRequestStatus contains references and bounded diagnostics, never input values.
type RunRequestStatus struct {
	Closure            string                 `json:"closure,omitempty"`
	ObservedGeneration int64                  `json:"observedGeneration,omitempty"`
	Phase              RunRequestPhase        `json:"phase,omitempty"`
	Reason             string                 `json:"reason,omitempty"`
	Message            string                 `json:"message,omitempty"`
	StackRef           *RunRequestStackRef    `json:"stackRef,omitempty"`
	Workflow           *RunRequestWorkflowRef `json:"workflow,omitempty"`
	Sequence           int64                  `json:"sequence,omitempty"`
	Attempt            int64                  `json:"attempt,omitempty"`
	BaseIntentHash     string                 `json:"baseIntentHash,omitempty"`
	OverridesHash      string                 `json:"overridesHash,omitempty"`
	IntentHash         string                 `json:"intentHash,omitempty"`
	AcceptedAt         *metav1.Time           `json:"acceptedAt,omitempty"`
	StartedAt          *metav1.Time           `json:"startedAt,omitempty"`
	FinishedAt         *metav1.Time           `json:"finishedAt,omitempty"`
}

type SourceRef struct {
	Repository string `json:"repository"`
	Path       string `json:"path"`
	Version    string `json:"version,omitempty"`
}
type Dependency struct {
	CheckOutputKeys     []string `json:"checkOutputKeys,omitempty"`
	CheckOnOutputChange bool     `json:"checkOnOutputChange,omitempty"`
	Name                string   `json:"name"`
}
type RetryPolicy struct {
	Strategy    string `json:"strategy,omitempty"`
	Interval    string `json:"interval,omitempty"`
	MaxInterval string `json:"maxInterval,omitempty"`
	MaxRetries  int    `json:"maxRetries,omitempty"`
}
type WorkflowRef struct {
	Name string `json:"name"`
}
type DeletionPolicy string

const DeletionPolicyDestroy DeletionPolicy = "Destroy"

type DriftCheckSchedule struct {
	Cron     string `json:"cron"`
	TimeZone string `json:"timeZone"`
}

const (
	DriftReadOnly  = "ReadOnly"
	DriftReconcile = "Reconcile"
)

type StackSpec struct {
	WorkflowRef      *WorkflowRef               `json:"workflowRef,omitempty"`
	PipelineRef      *WorkflowRef               `json:"pipelineRef,omitempty"`
	SourceRef        SourceRef                  `json:"sourceRef"`
	Inputs           map[string]any             `json:"inputs,omitempty"`
	Outputs          []string                   `json:"outputs,omitempty"`
	InputRefs        map[string]OutputReference `json:"inputRefs,omitempty"`
	ExecutionData    []string                   `json:"executionData,omitempty"`
	AllowedOverrides map[string]OverrideRule    `json:"allowedOverrides,omitempty"`
	DependsOn        []Dependency               `json:"dependsOn,omitempty"`
	Suspend          bool                       `json:"suspend,omitempty"`
	Lifecycle        struct {
		Destroy        bool           `json:"destroy,omitempty"`
		DeletionPolicy DeletionPolicy `json:"deletionPolicy,omitempty"`
	} `json:"lifecycle,omitempty"`
	Reconciliation struct {
		Mode               ReconciliationMode  `json:"mode,omitempty"`
		DriftCheckInterval string              `json:"driftCheckInterval,omitempty"`
		DriftCheckMode     string              `json:"driftCheckMode,omitempty"`
		DriftCheckSchedule *DriftCheckSchedule `json:"driftCheckSchedule,omitempty"`
		RetryPolicy        RetryPolicy         `json:"retryPolicy,omitempty"`
	} `json:"reconciliation,omitempty"`
}
type StackStatus struct {
	ObservedGeneration int64              `json:"observedGeneration,omitempty"`
	Conditions         []metav1.Condition `json:"conditions,omitempty"`
}
