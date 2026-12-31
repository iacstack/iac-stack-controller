package summary

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"regexp"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

var digest = regexp.MustCompile("^[a-f0-9]{64}$")

func revisionDigest(s *unstructured.Unstructured) string {
	b, _ := json.Marshal(s.GetAnnotations()["iacstack.io/revision"])
	return fmt.Sprintf("%x", sha256.Sum256(b))
}

func details(s *unstructured.Unstructured, st, r, v Data, now time.Time) {
	if b := ex.ReviewBinding(s, r, now); b != nil {
		if b["state"] == "Invalid" {
			v["review"] = "Invalid"
		}
		if b["state"] == "Current" && r["reviewBinding"] != nil && ex.ReviewAvailable(s, r, now) {
			v["review"] = "Current"
		}
		if r["acceptedApproval"] != nil {
			v["review"] = "Closed"
		}
	} else if r["approvalExpected"] != true {
		v["review"] = "NotApplicable"
	}
	v["authorization"] = authorization(st, r, now)
	switch {
	case v["reason"] == "RetryScheduled" && st["claim"] == nil:
		v["retry"] = "Scheduled"
	case r["retryBlockedReason"] == "EvidenceUnavailable":
	case r["retryEligible"] == true && r["retryBlockedReason"] == nil && r["reason"] == "ExecutionFailed" && r["closure"] == "Confirmed" && !at(r["finishedAt"]).IsZero() && !at(r["finishedAt"]).After(now) && r["observationEndedAt"] == nil && st["claim"] == nil:
		v["retry"] = "Available"
	case r["retryEligible"] == false:
		v["retry"] = "Unavailable"
	}
	d := obj(obj(st["result"])["details"])
	if d["policyWorkflowUID"] == r["workflowUID"] {
		switch d["policyDecision"] {
		case "AutoApply":
			v["policy"] = "Allowed"
		case "RequireApproval":
			v["policy"] = "Review required"
		case "Deny":
			v["policy"] = "Denied"
		}
	}
	// Publish only freshness, never values or user-supplied diagnostics.
	for key, label := range map[string]string{"executionDataPublication": "executionData", "outputPublication": "outputs", "outputContractV2": "outputs"} {
		pub := obj(st[key])
		if len(pub) == 0 || key == "outputPublication" && st["outputContractV2"] != nil {
			continue
		}
		uid, state := pub["uid"], pub["state"]
		if key == "outputContractV2" {
			uid, state = pub["producerUID"], pub["freshness"]
		}
		switch {
		case state == "Unavailable":
			v[label] = "Unavailable"
		case state == "Stale" || key == "outputContractV2" && pub["revision"] != revisionDigest(s) || uid != string(s.GetUID()) || pub["sequence"] != r["sequence"] || pub["workflowUID"] != r["workflowUID"] || pub["intentHash"] != r["intentHash"]:
			v[label] = "Stale"
		case state == "Collected" && label == "executionData":
			v[label] = "Collected"
		case state == "Fresh" && label == "outputs":
			v[label] = "Fresh"
			if key == "outputContractV2" {
				switch pub["comparison"] {
				case "Baseline", "Changed", "Unchanged":
					v["comparison"] = pub["comparison"]
				}
			}
		}
	}
}

// A persisted receipt describes a past claim only. Do not expose credentials
// or provide a predicate that can be substituted for controller.readClaim.
func authorization(st, r Data, now time.Time) string {
	claim := obj(st["claim"])
	if len(claim) > 0 {
		if _, ok := obj(r["integration"])["controllerClaim"].(bool); !ok && obj(r["integration"])["controllerClaim"] != nil {
			return "Unknown"
		}
		if str(r["authorization"]) == "" || claim["authorization"] != r["authorization"] || claim["workflow"] != r["workflow"] || claim["intentHash"] != r["intentHash"] {
			return "Unknown"
		}
		if obj(r["integration"])["controllerClaim"] == true {
			grant := obj(r["grant"])
			accepted := at(claim["acceptedAt"])
			policy, ok := grant["policy"].(string)
			if !ok || policy != "" && !digest.MatchString(policy) || !digest.MatchString(str(grant["id"])) ||
				!ex.ValidOpaque(str(grant["token"])) || !ex.ValidOpaque(str(claim["uid"])) || claim["workflowUID"] != r["workflowUID"] || str(grant["id"]) == "" || grant["id"] != claim["grantID"] || grant["token"] != r["authorization"] || accepted.IsZero() || accepted.After(now) || !accepted.Before(at(grant["expiresAt"])) {
				return "Unknown"
			}
		} else if claim["grantID"] != nil || claim["uid"] != nil || claim["workflowUID"] != nil {
			return "Unknown"
		}
		return "Claimed"
	}
	if r["phase"] == "AuthorizationRequested" {
		return "Requested"
	}
	if r["authorization"] == nil {
		return "NotRequested"
	}
	return "Unknown"
}
