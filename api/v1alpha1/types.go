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

type SourceRef struct {
	Repository string `json:"repository"`
	Path       string `json:"path"`
	Version    string `json:"version,omitempty"`
}
type Dependency struct {
	Name string `json:"name"`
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

type StackSpec struct {
	WorkflowRef *WorkflowRef      `json:"workflowRef,omitempty"`
	SourceRef   SourceRef         `json:"sourceRef"`
	Inputs      map[string]string `json:"inputs,omitempty"`
	DependsOn   []Dependency      `json:"dependsOn,omitempty"`
	Suspend     bool              `json:"suspend,omitempty"`
	Lifecycle   struct {
		Destroy        bool           `json:"destroy,omitempty"`
		DeletionPolicy DeletionPolicy `json:"deletionPolicy,omitempty"`
	} `json:"lifecycle,omitempty"`
	Reconciliation struct {
		DriftCheckInterval string              `json:"driftCheckInterval,omitempty"`
		DriftCheckSchedule *DriftCheckSchedule `json:"driftCheckSchedule,omitempty"`
		RetryPolicy        RetryPolicy         `json:"retryPolicy,omitempty"`
	} `json:"reconciliation,omitempty"`
}
type StackStatus struct {
	ObservedGeneration int64              `json:"observedGeneration,omitempty"`
	Conditions         []metav1.Condition `json:"conditions,omitempty"`
}
