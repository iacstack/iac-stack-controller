package argo

import (
	"context"
	"encoding/json"
	"fmt"
	"reflect"
	"strings"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// The global output survives native suspend timeouts. The matching input
// ties the announcement to the actual Suspend node, not its display name.
func approvalGate(w *unstructured.Unstructured, output string, req execution.Request) (*execution.ApprovalGate, bool, error) {
	if output == "" {
		return nil, false, nil
	}
	status := obj(w.Object["status"])
	var raw string
	for _, item := range arr(obj(status["outputs"])["parameters"]) {
		p := obj(item)
		if p["name"] == output {
			if raw != "" || str(p["value"]) == "" {
				return nil, true, fmt.Errorf("invalid approval announcement")
			}
			raw = str(p["value"])
		}
	}
	if raw == "" {
		return nil, false, nil
	}
	var request execution.ApprovalRequest
	if !execution.DecodeOutput(raw, &request) || !request.Valid(req.Identity) {
		return nil, true, fmt.Errorf("invalid approval announcement")
	}
	var nodeID, artifactNode, delivered string
	pending := false
	var deliveredAt time.Time
	for id, entry := range obj(status["nodes"]) {
		node := obj(entry)
		for _, item := range arr(obj(node["outputs"])["artifacts"]) {
			if obj(item)["name"] == request.Artifact {
				if artifactNode != "" {
					return nil, true, fmt.Errorf("ambiguous review artifact")
				}
				artifactNode = id
			}
		}
		if node["type"] != "Suspend" {
			continue
		}
		for _, item := range arr(obj(node["inputs"])["parameters"]) {
			p := obj(item)
			if p["name"] != execution.ApprovalParameter || p["value"] != raw {
				continue
			}
			if nodeID != "" {
				return nil, true, fmt.Errorf("ambiguous approval node")
			}
			nodeID = id
			pending = node["phase"] == "Running"
			deliveredAt, _ = time.Parse(time.RFC3339, str(node["finishedAt"]))
			for _, item := range arr(obj(node["outputs"])["parameters"]) {
				p := obj(item)
				if p["name"] == execution.DecisionParameter {
					delivered = str(p["value"])
				}
			}
		}
	}
	if nodeID == "" || artifactNode == "" || w.GetUID() == "" {
		return nil, true, nil
	}
	return &execution.ApprovalGate{ApprovalRequest: request, WorkflowUID: string(w.GetUID()),
		NodeID: nodeID, ArtifactNodeID: artifactNode, Pending: pending, Delivered: delivered, DeliveredAt: deliveredAt}, true, nil
}

func (a *Adapter) DeliverApproval(ctx context.Context, req execution.Request, want execution.ApprovalGate, d execution.ApprovalDecision, now time.Time) error {
	w, err := a.Raw(ctx, req.Workflow)
	if err != nil {
		return err
	}
	if w == nil || !a.valid(w, req) {
		return fmt.Errorf("workflow identity changed")
	}
	gate, _, err := approvalGate(w, a.Config.Parameters.Output.ApprovalRequest, req)
	if err != nil || gate == nil || !gate.Pending || gate.WorkflowUID != want.WorkflowUID ||
		gate.ArtifactNodeID != want.ArtifactNodeID || !reflect.DeepEqual(gate.Preview, want.Preview) || gate.NodeID != want.NodeID || gate.PlanID != want.PlanID || !gate.ExpiresAt.Equal(want.ExpiresAt) ||
		!now.Before(gate.ExpiresAt) || !d.ValidFor(*gate, req) || obj(w.Object["spec"])["shutdown"] != nil {
		return fmt.Errorf("approval gate no longer matches")
	}
	node := obj(obj(obj(w.Object["status"])["nodes"])[gate.NodeID])
	params := arr(obj(node["outputs"])["parameters"])
	values := map[string]string{execution.DecisionParameter: d.Decision}
	for _, k := range gate.Required {
		values[k] = d.Fields[k]
	}
	for _, item := range params {
		p := obj(item)
		k := str(p["name"])
		value, ok := values[k]
		if !ok || obj(p["valueFrom"])["supplied"] == nil || p["globalName"] != nil {
			return fmt.Errorf("unexpected approval output")
		}
		p["value"] = value
		delete(values, k)
	}
	if len(values) != 0 {
		return fmt.Errorf("missing approval output")
	}
	// JSON Patch tests the object version and node phase as one operation.
	// Nothing else in the Workflow, including other suspended nodes, is changed.
	nodePath := "/status/nodes/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(gate.NodeID)
	patch, err := json.Marshal([]M{
		{"op": "test", "path": "/metadata/resourceVersion", "value": w.GetResourceVersion()},
		{"op": "test", "path": "/metadata/uid", "value": string(w.GetUID())},
		{"op": "test", "path": nodePath + "/phase", "value": "Running"},
		{"op": "replace", "path": nodePath + "/outputs/parameters", "value": params},
		{"op": "replace", "path": nodePath + "/phase", "value": "Succeeded"},
		{"op": "add", "path": nodePath + "/finishedAt", "value": now.Format(time.RFC3339)},
	})
	if err != nil {
		return err
	}
	return a.Client.Patch(ctx, w, client.RawPatch(types.JSONPatchType, patch))
}
