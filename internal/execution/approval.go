package execution

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"time"
	"unicode"

	"k8s.io/apimachinery/pkg/util/validation"
)

const ApprovalParameter = "iacstack-approval-request"
const DecisionParameter = "approval"

const MaxPreviewBytes = 512 * 1024

// Preview describes the exact sanitized bytes. It never replaces the saved plan token.
type Preview struct {
	Digest      string `json:"sha256"`
	Size        int64  `json:"size"`
	MediaType   string `json:"mediaType"`
	WorkflowUID string `json:"workflowUID"`
}

func (p Preview) Valid() bool {
	return digest.MatchString(p.Digest) && p.Size > 0 && p.Size <= MaxPreviewBytes && p.MediaType == "text/plain" && ValidOpaque(p.WorkflowUID)
}
func (p Preview) Matches(data []byte, uid string) bool {
	return p.Valid() && uid == p.WorkflowUID && p.Size == int64(len(data)) && p.Digest == fmt.Sprintf("%x", sha256.Sum256(data))
}

// ApprovalRequest is a signal from a trusted workflow, never an approval.
type ApprovalRequest struct {
	Preview *Preview `json:"preview,omitempty"`
	Identity
	PlanID    string    `json:"planID"`
	Artifact  string    `json:"artifact"`
	ExpiresAt time.Time `json:"expiresAt"`
	Required  []string  `json:"required,omitempty"`
}

func (a ApprovalRequest) Valid(i Identity) bool {
	if a.Preview != nil && (!a.Preview.Valid() || a.Preview.Digest == a.PlanID) {
		return false
	}
	if a.Identity != i || !digest.MatchString(a.PlanID) ||
		len(validation.IsDNS1123Label(a.Artifact)) != 0 || a.ExpiresAt.IsZero() || len(a.Required) > 6 {
		return false
	}
	seen := map[string]bool{}
	for _, k := range a.Required {
		if k == DecisionParameter || len(validation.IsDNS1123Label(k)) != 0 || seen[k] {
			return false
		}
		seen[k] = true
	}
	return true
}

type ApprovalGate struct {
	ApprovalRequest
	WorkflowUID    string    `json:"workflowUID"`
	NodeID         string    `json:"nodeID"`
	ArtifactNodeID string    `json:"artifactNodeID"`
	Pending        bool      `json:"pending"`
	Delivered      string    `json:"-"`
	DeliveredAt    time.Time `json:"-"`
}

func (a ApprovalGate) RecordName(stackUID string) string {
	key, _ := json.Marshal([]string{stackUID, a.WorkflowUID, a.NodeID, a.PlanID})
	return fmt.Sprintf("approval-%x", sha256.Sum256(key))
}

type ApprovalDecision struct {
	ReviewDigest string            `json:"reviewDigest,omitempty"`
	Stack        string            `json:"stack"`
	StackUID     string            `json:"stackUID"`
	WorkflowUID  string            `json:"workflowUID"`
	NodeID       string            `json:"nodeID"`
	PlanID       string            `json:"planID"`
	Decision     string            `json:"decision"`
	Fields       map[string]string `json:"fields,omitempty"`
}

func (d ApprovalDecision) ValidFor(a ApprovalGate, req Request) bool {
	if d.Decision == "Approve" && a.Preview != nil && (!a.Preview.Valid() || a.Preview.WorkflowUID != a.WorkflowUID || d.ReviewDigest != a.Preview.Digest) {
		return false
	}
	if a.Preview == nil && d.ReviewDigest != "" {
		return false
	}
	if d.Stack != req.Intent.Stack || d.StackUID != req.Intent.UID ||
		d.WorkflowUID != a.WorkflowUID || d.NodeID != a.NodeID || d.PlanID != a.PlanID ||
		(d.Decision != "Approve" && d.Decision != "Reject") || len(d.Fields) > len(a.Required) {
		return false
	}
	// A rejection must not be held up when the approver cannot supply a CHG.
	if d.Decision == "Approve" && len(d.Fields) != len(a.Required) {
		return false
	}
	expected := map[string]bool{}
	for _, k := range a.Required {
		expected[k] = true
	}
	for k, v := range d.Fields {
		if !expected[k] || v == "" || len(v) > 160 || containsControl(v) {
			return false
		}
	}
	return true
}

func containsControl(s string) bool {
	for _, r := range s {
		if unicode.IsControl(r) {
			return true
		}
	}
	return false
}

// ApprovalEngine delivers only to a previously verified suspended node.
type ApprovalEngine interface {
	DeliverApproval(context.Context, Request, ApprovalGate, ApprovalDecision, time.Time) error
}
