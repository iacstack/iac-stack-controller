package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"reflect"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

// Project only public fields. An omitted capability is unknown.
type capabilityView struct {
	ResolutionHash  string `json:"resolutionHash,omitempty"`
	Version         string `json:"version"`
	Alias           string `json:"alias"`
	Engine          string `json:"engine"`
	Generation      int64  `json:"generation"`
	IntentHash      string `json:"intentHash"`
	IntegrationHash string `json:"integrationHash"`
	ClaimProtocol   string `json:"claimProtocol,omitempty"`
	ManagedApproval *bool  `json:"managedApproval,omitempty"`
	ReviewDigest    *bool  `json:"reviewDigest,omitempty"`
	Check           *bool  `json:"check,omitempty"`
	Retry           *bool  `json:"retry,omitempty"`
}
type checkReceipt struct {
	Name        string `json:"name,omitempty"`
	UID         string `json:"uid,omitempty"`
	EventID     string `json:"eventID,omitempty"`
	WorkflowUID string `json:"workflowUID,omitempty"`
	Phase       string `json:"phase"`
	Reason      string `json:"reason,omitempty"`
	Closure     string `json:"closure,omitempty"`
	FinishedAt  string `json:"finishedAt,omitempty"`
}

func submitCheck(ctx context.Context, opt operatorOptions, kube kubeCall, raw []byte, out io.Writer) error {
	var stack fleetStack
	var s unstructured.Unstructured
	if json.Unmarshal(raw, &stack) != nil || s.UnmarshalJSON(raw) != nil {
		return errors.New("invalid stack")
	}
	caps := stack.Status.Capabilities
	if caps == nil || caps.Version != "v1" || caps.Check == nil || !*caps.Check {
		return errors.New("UnsupportedIntegration: no registered read-only check")
	}
	if caps.Generation != s.GetGeneration() || caps.IntentHash == "" || caps.IntegrationHash == "" || caps.Alias == "" {
		return errors.New("StaleTarget: wait for current capabilities")
	}
	q := execution.Object("IaCStackCheckRequest")
	q.SetNamespace(opt.namespace)
	q.SetName(opt.checkName)
	q.Object["spec"] = map[string]any{"operation": "Check", "stackRef": map[string]any{"name": opt.stack, "uid": string(s.GetUID()), "generation": s.GetGeneration(), "revisionAnnotation": s.GetAnnotations()[api.RevisionAnnotation]}, "alias": caps.Alias, "intentHash": caps.IntentHash, "integrationHash": caps.IntegrationHash}
	if caps.ResolutionHash != "" {
		q.Object["spec"].(map[string]any)["resolutionHash"] = caps.ResolutionHash
	}
	wire, err := q.MarshalJSON()
	if err != nil {
		return err
	}
	var buf bytes.Buffer
	err = kube(ctx, bytes.NewReader(wire), &buf, "-n", opt.namespace, "create", "--validate=strict", "-f", "-", "-o", "json")
	result := buf.Bytes()
	if err != nil {
		result, err = captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstackcheckrequests.iacstack.io", q.GetName(), "-o", "json")
		if err != nil {
			return fmt.Errorf("could not confirm check %s, inspect this name before retrying", q.GetName())
		}
	}
	var saved unstructured.Unstructured
	var receipt struct{ Status checkReceipt }
	if saved.UnmarshalJSON(result) != nil || saved.GroupVersionKind() != q.GroupVersionKind() || saved.GetName() != q.GetName() || saved.GetNamespace() != opt.namespace || saved.GetUID() == "" || !reflect.DeepEqual(saved.Object["spec"], q.Object["spec"]) || json.Unmarshal(result, &receipt) != nil {
		return errors.New("conflicting check request")
	}
	view := receipt.Status
	view.Name, view.UID = q.GetName(), string(saved.GetUID())
	if view.Phase == "" {
		view.Phase = "Submitted"
	}
	if opt.output == "json" {
		return json.NewEncoder(out).Encode(map[string]any{"namespace": opt.namespace, "spec": q.Object["spec"], "receipt": view})
	}
	_, err = fmt.Fprintf(out, "%s/%s Check requestPhase=%s request=%s uid=%s %s\n", opt.namespace, opt.stack, terminalCell(view.Phase), view.Name, view.UID, terminalCell(view.Reason))
	return err
}
