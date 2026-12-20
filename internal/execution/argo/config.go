package argo

import (
	"fmt"
	"strings"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/util/validation"
)

type TemplateRef struct {
	Name string `json:"name"`
}
type InputParameters struct {
	Intent string `json:"intent"`
}
type OutputParameters struct {
	State            string `json:"state"`
	Authorization    string `json:"authorization"`
	Result           string `json:"result"`
	ResolvedSource   string `json:"resolvedSource,omitempty"`
	ExecutionBinding string `json:"executionBinding,omitempty"`
	ApprovalRequest  string `json:"approvalRequest,omitempty"`
}
type Parameters struct {
	Input  InputParameters  `json:"input"`
	Output OutputParameters `json:"output"`
}
type ContractConfig struct {
	Authorization *bool `json:"authorization,omitempty"`
}

type WorkflowConfig struct {
	Contract           ContractConfig `json:"contract,omitempty"`
	Namespace          string         `json:"namespace,omitempty"`
	NamespaceMode      string         `json:"namespaceMode,omitempty"`
	TemplateRef        TemplateRef    `json:"templateRef"`
	ServiceAccountName string         `json:"serviceAccountName"`
	Parameters         Parameters     `json:"parameters"`
}

func validName(label, v string, ns bool) error {
	var errors []string
	if ns {
		errors = validation.IsDNS1123Label(v)
	} else {
		errors = validation.IsDNS1123Subdomain(v)
	}
	if len(errors) > 0 {
		return fmt.Errorf("%s: %s", label, strings.Join(errors, ", "))
	}
	return nil
}
func distinct(label string, values ...string) error {
	seen := map[string]bool{}
	for _, v := range values {
		if e := validName(label, v, false); e != nil {
			return e
		}
		if seen[v] {
			return fmt.Errorf("%s: nome duplicado %q", label, v)
		}
		seen[v] = true
	}
	return nil
}
func (w WorkflowConfig) RequiresAuthorization() bool {
	return w.Contract.Authorization == nil || *w.Contract.Authorization
}

// UsesStackNamespace reports whether this platform-managed integration is local to each stack.
func (w WorkflowConfig) UsesStackNamespace() bool {
	return w.NamespaceMode == "stack"
}

// ForStackNamespace resolves placement before an attempt is created or looked up.
// The returned configuration is concrete so the persisted executor snapshot pins that namespace.
func (w WorkflowConfig) ForStackNamespace(namespace string) (WorkflowConfig, error) {
	if err := w.Validate(); err != nil {
		return WorkflowConfig{}, err
	}
	if !w.UsesStackNamespace() {
		return w, nil
	}
	if err := validName("stack namespace", namespace, true); err != nil {
		return WorkflowConfig{}, err
	}
	w.Namespace, w.NamespaceMode = namespace, ""
	return w, nil
}

// executionBindingName is the Argo output label, not the execution payload.
// resolvedSource remains a backwards-compatible registry key.
func (p OutputParameters) executionBindingName() string {
	if p.ExecutionBinding != "" {
		return p.ExecutionBinding
	}
	return p.ResolvedSource
}

func (w WorkflowConfig) Validate() error {
	switch w.NamespaceMode {
	case "":
		if err := validName("workflow.namespace", w.Namespace, true); err != nil {
			return err
		}
	case "stack":
		if w.Namespace != "" {
			return fmt.Errorf("workflow.namespace must be unset for namespaceMode stack")
		}
	default:
		return fmt.Errorf("workflow.namespaceMode must be unset or stack")
	}
	if e := validName("workflow.templateRef.name", w.TemplateRef.Name, false); e != nil {
		return e
	}
	if e := validName("workflow.serviceAccountName", w.ServiceAccountName, false); e != nil {
		return e
	}
	if e := validName("workflow.parameters.input.intent", w.Parameters.Input.Intent, false); e != nil {
		return e
	}
	p := w.Parameters.Output
	if p.ExecutionBinding != "" && p.ResolvedSource != "" && p.ExecutionBinding != p.ResolvedSource {
		return fmt.Errorf("workflow.parameters.output.executionBinding and resolvedSource must name the same output when both are set")
	}
	outputs := []string{p.Result, p.executionBindingName()}
	if p.State != "" {
		outputs = append(outputs, p.State)
	}
	if p.ApprovalRequest != "" {
		if !w.RequiresAuthorization() || p.State == "" {
			return fmt.Errorf("approvalRequest requires state and technical authorization")
		}
		outputs = append(outputs, p.ApprovalRequest)
	}
	if w.RequiresAuthorization() || p.Authorization != "" {
		outputs = append(outputs, p.Authorization)
	}
	return distinct("workflow.parameters.output", outputs...)
}

func (w WorkflowConfig) Snapshot() execution.Data {
	snapshot := execution.Data{
		"namespace": w.Namespace, "templateRef": w.TemplateRef.Name, "serviceAccountName": w.ServiceAccountName,
		"intent": w.Parameters.Input.Intent, "state": w.Parameters.Output.State,
		"authorization": w.Parameters.Output.Authorization, "result": w.Parameters.Output.Result,
		// Keep the persisted snapshot key stable for older attempts and rollbacks.
		"resolvedSource": w.Parameters.Output.executionBindingName(),
	}
	if w.Parameters.Output.ApprovalRequest != "" {
		snapshot["approvalRequest"] = w.Parameters.Output.ApprovalRequest
	}
	if !w.RequiresAuthorization() {
		snapshot["authorizationRequired"] = false
	}
	return snapshot
}
