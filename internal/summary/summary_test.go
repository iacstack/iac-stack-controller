package summary

import (
	"encoding/json"
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

var now = time.Date(2026, 12, 31, 12, 0, 0, 0, time.UTC)

func fixture(engine string) (*unstructured.Unstructured, Data, Data, Data) {
	i := Data{"namespace": "team", "stack": "web", "uid": "stack-uid", "generation": int64(2), "operation": "apply"}
	id := ex.AttemptIdentity(i, 3)
	g := ex.ApprovalGate{ApprovalRequest: ex.ApprovalRequest{Identity: id, PlanID: strings.Repeat("a", 64), Artifact: "plan", ExpiresAt: now.Add(time.Hour)}, WorkflowUID: "native-3", NodeID: "review", Pending: true}
	body, _ := json.Marshal(g)
	var gate Data
	_ = json.Unmarshal(body, &gate)
	gate["recordName"] = g.RecordName("stack-uid")
	r := Data{"workflowUID": g.WorkflowUID, "intent": i, "workflow": id.Workflow, "intentHash": id.IntentHash, "sequence": int64(3), "integration": Data{"engine": engine, "namespace": "exec"}, "phase": "Waiting", "approvalState": "Pending", "approval": gate, "closure": "Active"}
	c := Data{"type": "ExecutionWaiting", "status": "True", "observedGeneration": int64(2), "reason": "Waiting"}
	st := Data{"execution": r, "observedGeneration": int64(2), "conditions": []any{c}}
	s := &unstructured.Unstructured{Object: Data{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": Data{"uid": "stack-uid", "name": "web", "namespace": "team", "generation": int64(2)}, "status": st}}
	r["reviewBinding"] = ex.ReviewBinding(s, r, now)
	return s, st, r, c
}
func want(t *testing.T, v Data, expected Data) {
	t.Helper()
	for k, x := range expected {
		if v[k] != x {
			t.Fatalf("%s = %v, want %v (summary %v)", k, v[k], x, v)
		}
	}
}
func TestOperationalDecisionAndDelivery(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, d := range []string{"Approve", "Reject"} {
			t.Run(engine+d, func(t *testing.T) {
				s, st, r, c := fixture(engine)
				want(t, Read(s, now), Data{"evidence": "Unknown"})
				st["summary"] = Project(s, now)
				want(t, Read(s, now), Data{"approval": "Pending", "status": "Awaiting approval", "nextAction": "Review plan", "owner": "Reviewer"})
				want(t, Project(s, now.Add(time.Hour)), Data{"approval": "Expired"})
				if Read(s, now.Add(time.Hour))["nextAction"] == "Review plan" {
					t.Fatal("expired review")
				}
				g := obj(r["approval"])
				a := Data{"workflowUID": r["workflowUID"], "nodeID": g["nodeID"], "recordName": g["recordName"], "recordUID": "decision-uid", "planID": g["planID"], "decision": d}
				r["acceptedApproval"], r["approvalState"] = a, "Accepted"
				human := map[string]string{"Approve": "Approved", "Reject": "Rejected"}[d]
				want(t, Project(s, now), Data{"approval": human, "delivery": "Pending", "authorization": "NotRequested", "nextAction": "Wait"})
				for _, key := range []string{"recordName", "planID", "workflowUID", "nodeID"} {
					old := a[key]
					a[key] = "different"
					want(t, Project(s, now), Data{"approval": "Invalid", "status": "Blocked"})
					a[key] = old
				}
				r["approvalState"] = "DecisionChanged"
				want(t, Project(s, now), Data{"approval": "Decision changed", "nextAction": "Verify outcome"})
				r["approvalState"] = "InvalidDecision"
				want(t, Project(s, now), Data{"approval": "Invalid"})
				g["pending"], r["approvalState"], r["approvalDeliveredAt"] = false, "Delivered", now.Format(time.RFC3339)
				want(t, Project(s, now), Data{"approval": human, "delivery": "Confirmed"})
				delete(r, "acceptedApproval")
				want(t, Project(s, now), Data{"approval": "Unknown"})
				r["acceptedApproval"] = a
				if d == "Approve" {
					r["phase"], c["type"], c["reason"] = "AuthorizationRequested", "Reconciling", "AuthorizationRequested"
					r["authorization"] = "never-display-this-value"
					want(t, Project(s, now), Data{"status": "Awaiting authorization", "authorization": "Requested", "approval": "Approved"})
					st["claim"] = Data{"authorization": r["authorization"], "workflow": r["workflow"], "intentHash": r["intentHash"]}
					c["reason"], r["phase"] = "Applying", "Applying"
					v := Project(s, now)
					want(t, v, Data{"status": "Applying", "authorization": "Claimed", "effect": "Unknown", "approval": "Approved"})
					raw, _ := json.Marshal(v)
					if strings.Contains(string(raw), "never-display") || strings.Contains(string(raw), strings.Repeat("a", 64)) {
						t.Fatal("sensitive evidence escaped")
					}
					c["type"], c["reason"], r["phase"] = "ReconcileBlocked", "OutcomeUncertain", "Blocked"
					want(t, Project(s, now), Data{"effect": "Uncertain", "nextAction": "Verify outcome"})
				}
				r["sequence"] = int64(4)
				want(t, Project(s, now), Data{"approval": "Unknown", "evidence": "Stale"})
			})
		}
	}
}
func TestOperationalDriftCheckAndRecovery(t *testing.T) {
	s, st, r, c := fixture("argo")
	delete(r, "approval")
	delete(r, "approvalState")
	delete(r, "reviewBinding")
	r["drift"], r["phase"], c["type"], c["reason"] = true, "Running", "DriftDetected", "ExternalChange"
	want(t, Project(s, now), Data{"drift": "Detected", "driftCondition": "DriftDetected", "approval": "NotApplicable"})
	st["observedGeneration"] = int64(1)
	want(t, Project(s, now), Data{"drift": "Unknown", "evidence": "Stale"})
	st["observedGeneration"] = int64(2)
	c["type"], c["reason"], r["phase"], r["closure"], r["reason"] = "Ready", "Verified", "Succeeded", "Confirmed", "Verified"
	t0 := now.Add(-time.Minute).Format(time.RFC3339)
	r["finishedAt"] = t0
	want(t, Project(s, now), Data{"drift": "Unknown"})
	d := Data{"version": "v1", "stackUID": "stack-uid", "reason": "Confirmed", "observedGeneration": int64(2), "evidenceUID": "native-3", "state": "InSync", "source": "Reconcile", "lastObservedAt": t0}
	st["driftObservation"] = d
	want(t, Project(s, now), Data{"drift": "InSync", "effect": "Verified"})
	st["capabilities"] = Data{"resolutionHash": "current"}
	d["source"], d["state"], d["evidenceUID"] = "Check", "Detected", "check"
	q := Data{"uid": "check", "baseWorkflowUID": "native-3", "workflowUID": "native-check", "phase": "Succeeded", "reason": "ChangesDetected", "closure": "Confirmed", "finishedAt": t0, "resolutionHash": "current"}
	st["check"] = q
	want(t, Project(s, now), Data{"drift": "Detected", "nextAction": "Verify outcome"})
	q["baseWorkflowUID"] = "old"
	want(t, Project(s, now), Data{"drift": "Unknown"})
	q["baseWorkflowUID"], q["reason"], d["state"] = "native-3", "NoChanges", "InSync"
	want(t, Project(s, now), Data{"drift": "InSync", "status": "Ready"})
	s.Object["spec"] = Data{"reconciliation": Data{"driftCheckInterval": "30s"}}
	want(t, Project(s, now), Data{"drift": "Unknown"})
	s.Object["spec"] = Data{"reconciliation": Data{"driftCheckSchedule": Data{"cron": "* * * * *", "timeZone": "UTC"}}}
	want(t, Project(s, at(t0)), Data{"drift": "InSync"})
	want(t, Project(s, now), Data{"drift": "Unknown"})
}
func TestOperationalFailurePolicyRetryAndBaseline(t *testing.T) {
	s, st, r, c := fixture("tekton")
	delete(r, "approval")
	delete(r, "approvalState")
	delete(r, "reviewBinding")
	c["type"], c["reason"], r["phase"], r["reason"], r["closure"], r["finishedAt"] = "Failed", "ExecutionFailed", "Failed", "ExecutionFailed", "Confirmed", now.Format(time.RFC3339)
	r["retryEligible"] = true
	st["result"] = Data{"details": Data{"policyWorkflowUID": r["workflowUID"], "policyDecision": "AutoApply"}}
	want(t, Project(s, now), Data{"status": "Failed", "closure": "Confirmed", "effect": "Unknown", "policy": "Allowed", "retry": "Available"})
	c["reason"] = "RetryScheduled"
	want(t, Project(s, now), Data{"retry": "Scheduled", "nextAction": "Wait", "status": "Queued"})
	obj(obj(st["result"])["details"])["policyWorkflowUID"] = "old"
	want(t, Project(s, now), Data{"policy": "Unknown"})
	c["type"], c["reason"], r["phase"], r["reason"] = "Ready", "Verified", "Succeeded", "Verified"
	pub := Data{"revision": revisionDigest(s), "freshness": "Fresh", "producerUID": "stack-uid", "workflowUID": r["workflowUID"], "intentHash": r["intentHash"], "sequence": r["sequence"], "comparison": "Baseline"}
	st["outputContractV2"] = pub
	want(t, Project(s, now), Data{"outputs": "Fresh", "comparison": "Baseline"})
	pub["sequence"] = int64(1)
	want(t, Project(s, now), Data{"outputs": "Stale", "comparison": "Unknown"})
	pub["freshness"] = "Unavailable"
	want(t, Project(s, now), Data{"outputs": "Unavailable"})
}

func TestOperationalClaimReceipt(t *testing.T) {
	s, st, r, c := fixture("argo")
	delete(r, "approval")
	delete(r, "approvalState")
	c["type"], c["reason"], r["phase"] = "Reconciling", "Applying", "Applying"
	obj(r["integration"])["controllerClaim"] = true
	id := strings.Repeat("b", 64)
	r["authorization"] = "credential"
	r["grant"] = Data{"id": id, "token": "credential", "policy": "", "expiresAt": now.Add(-time.Minute).Format(time.RFC3339)}
	receipt := Data{"grantID": id, "uid": "receipt", "workflowUID": r["workflowUID"], "workflow": r["workflow"], "intentHash": r["intentHash"], "authorization": "credential", "acceptedAt": now.Add(-2 * time.Minute).Format(time.RFC3339)}
	st["claim"] = receipt
	want(t, Project(s, now), Data{"authorization": "Claimed", "effect": "Unknown"})
	for _, key := range []string{"acceptedAt", "uid", "workflowUID", "grantID", "authorization"} {
		old := receipt[key]
		delete(receipt, key)
		want(t, Project(s, now), Data{"authorization": "Unknown"})
		receipt[key] = old
	}
	receipt["acceptedAt"] = now.Format(time.RFC3339)
	want(t, Project(s, now), Data{"authorization": "Unknown"})
}
