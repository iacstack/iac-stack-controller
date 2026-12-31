// Package summary projects controller observations. Never use this view as a
// grant, a claim, a retry precondition or a substitute for the saved plan.
package summary

import (
	"encoding/json"
	"reflect"
	"strings"
	"time"
	_ "time/tzdata"

	"github.com/robfig/cron/v3"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

type Data = map[string]any

func obj(v any) Data      { d, _ := v.(Data); return d }
func str(v any) string    { s, _ := v.(string); return s }
func integer(v any) int64 { i, _ := v.(int64); return i }
func at(v any) time.Time  { t, _ := time.Parse(time.RFC3339Nano, str(v)); return t }
func Unknown() Data {
	v := Data{"version": "v1", "nextAction": "Verify outcome"}
	for _, key := range []string{
		"evidence", "status", "reason", "owner", "phase", "closure", "effect",
		"approval", "delivery", "review", "authorization", "retry", "policy",
		"outputs", "comparison", "executionData", "drift",
	} {
		v[key] = "Unknown"
	}
	return v
}

// Read rejects partial, old and forged projections. Re-check expiring evidence
// on read. Never silently promote an old observation to a new decision.
func Read(s *unstructured.Unstructured, now time.Time) Data {
	if s == nil {
		return Unknown()
	}
	saved := obj(obj(s.Object["status"])["summary"])
	if saved["version"] != "v1" {
		return Unknown()
	}
	live := Project(s, now)
	if !reflect.DeepEqual(live, saved) {
		// A deadline can pass before the next controller event. Only downgrade.
		if live["drift"] == "Unknown" {
			prior := live["drift"]
			live["drift"] = saved["drift"]
			same := reflect.DeepEqual(live, saved)
			live["drift"] = prior
			if same {
				return live
			}
		}
		return Unknown()
	}
	return live
}

func current(s *unstructured.Unstructured, st Data) Data {
	if s.GetGeneration() < 1 || s.GetUID() == "" || st["observedGeneration"] != s.GetGeneration() {
		return nil
	}
	rows, _ := st["conditions"].([]any)
	var found Data
	for _, v := range rows {
		c := obj(v)
		if c["status"] != "True" || c["observedGeneration"] != s.GetGeneration() {
			continue
		}
		if found != nil {
			return nil
		}
		found = c
	}
	return found
}

func bound(s *unstructured.Unstructured, r Data) bool {
	i := obj(r["intent"])
	seq := integer(r["sequence"])
	if seq < 1 || i["uid"] != string(s.GetUID()) || i["stack"] != s.GetName() || i["namespace"] != s.GetNamespace() ||
		str(i["revisionAnnotation"]) != s.GetAnnotations()["iacstack.io/revision"] ||
		(i["deleting"] == true) != (!s.GetDeletionTimestamp().IsZero()) || r["invalidExecution"] == true ||
		!ex.MatchesGeneration(s, integer(i["generation"]), r) || !ex.ValidOpaque(str(r["workflowUID"])) {
		return false
	}
	id := ex.AttemptIdentity(i, seq)
	return id.Workflow == r["workflow"] && id.IntentHash == r["intentHash"]
}

// Separate acceptance by the controller from delivery by the engine. Neither
// the technical phase nor an authorization token identifies a human decision.
func decision(s *unstructured.Unstructured, r Data, now time.Time) (string, string) {
	gate := obj(r["approval"])
	a := obj(r["acceptedApproval"])
	if len(gate) == 0 {
		if len(a) == 0 && r["approvalExpected"] != true && r["approvalState"] == nil {
			return "NotApplicable", "NotApplicable"
		}
		return "Unknown", "Unknown"
	}
	var g ex.ApprovalGate
	raw, err := json.Marshal(gate)
	if err != nil || json.Unmarshal(raw, &g) != nil || !g.Valid(g.Identity) || !ex.ValidOpaque(g.NodeID) ||
		g.Identity != ex.AttemptIdentity(obj(r["intent"]), integer(r["sequence"])) || g.Workflow != r["workflow"] || g.IntentHash != r["intentHash"] || g.WorkflowUID != r["workflowUID"] ||
		gate["recordName"] != g.RecordName(string(s.GetUID())) || r["invalidContract"] == true {
		return "Invalid", "Unknown"
	}
	switch r["approvalState"] {
	case "InvalidDecision":
		return "Invalid", "Unknown"
	case "DecisionChanged":
		return "Decision changed", "Unknown"
	}
	if len(a) > 0 {
		if !ex.ValidOpaque(str(a["recordUID"])) || a["recordName"] != gate["recordName"] ||
			a["workflowUID"] != g.WorkflowUID || a["nodeID"] != g.NodeID || a["planID"] != g.PlanID ||
			g.Preview != nil && (g.Preview.WorkflowUID != g.WorkflowUID || a["reviewDigest"] != g.Preview.Digest) ||
			g.Preview == nil && a["reviewDigest"] != nil {
			return "Invalid", "Unknown"
		}
		human := "Approved"
		if a["decision"] == "Reject" {
			human = "Rejected"
		} else if a["decision"] != "Approve" {
			return "Invalid", "Unknown"
		}
		switch r["approvalState"] {
		case "Pending":
			return "Decision changed", "Unknown"
		case "Delivered":
			when := at(r["approvalDeliveredAt"])
			if !g.Pending && !when.IsZero() && !when.After(now) && when.Before(g.ExpiresAt) {
				return human, "Confirmed"
			}
			return human, "Unknown"
		case "Closed":
			return human, "Closed"
		case "Expired":
			return human, "Expired"
		case "Accepted":
			if !now.Before(g.ExpiresAt) {
				return human, "Expired"
			}
			if g.Pending && r["phase"] == "Waiting" && r["closure"] == "Active" {
				return human, "Pending"
			}
		}
		return "Unknown", "Unknown"
	}
	if r["approvalState"] == "Closed" {
		return "Closed", "NotApplicable"
	}
	if r["approvalState"] == "Expired" || !now.Before(g.ExpiresAt) {
		return "Expired", "NotApplicable"
	}
	if r["approvalState"] == "Pending" && r["closure"] == "Active" && r["reviewBinding"] != nil && ex.ReviewAvailable(s, r, now) {
		return "Pending", "NotApplicable"
	}
	return "Unknown", "Unknown"
}

// Evaluate freshness only. Scheduling and admission remain controller decisions.
func covered(rec Data, observed, now time.Time) bool {
	if rec["driftCheckInterval"] != nil {
		delta, err := time.ParseDuration(str(rec["driftCheckInterval"]))
		return rec["driftCheckSchedule"] == nil && err == nil && delta > 0 && delta <= 24*time.Hour && now.Before(observed.Add(delta))
	}
	if rec["driftCheckSchedule"] == nil {
		return true
	}
	spec := obj(rec["driftCheckSchedule"])
	zone, expr := str(spec["timeZone"]), str(spec["cron"])
	if zone == "" || zone == "Local" || strings.ContainsAny(zone, " =\t\n\r") || strings.Contains(expr, "=") || len(strings.Fields(expr)) != 5 {
		return false
	}
	parser := cron.NewParser(cron.Minute | cron.Hour | cron.Dom | cron.Month | cron.Dow)
	calendar, err := parser.Parse("CRON_TZ=" + zone + " " + expr)
	return err == nil && now.Before(calendar.Next(observed))
}

func observed(s *unstructured.Unstructured, st, r, c Data, now time.Time) string {
	if r["runRequest"] != nil || r["invalidContract"] == true {
		return "Unknown"
	}
	active := r["closure"] == "Active" && r["finishedAt"] == nil && r["observationEndedAt"] == nil
	if active && (r["drift"] == true || c["type"] == "DriftDetected") {
		return "Detected"
	}
	d := obj(st["driftObservation"])
	t := at(d["lastObservedAt"])
	if d["stackUID"] != string(s.GetUID()) || d["observedGeneration"] != s.GetGeneration() || d["version"] != "v1" ||
		d["reason"] != "Confirmed" || t.IsZero() || t.After(now) || !ex.ValidOpaque(str(d["evidenceUID"])) {
		return "Unknown"
	}
	if obj(st["check"])["phase"] == "Reserved" {
		return "Unknown"
	}
	rec := obj(obj(s.Object["spec"])["reconciliation"])
	if !covered(rec, t, now) {
		return "Unknown"
	}
	if c["type"] != "Ready" || r["closure"] != "Confirmed" || r["phase"] != "Succeeded" ||
		r["observationEndedAt"] != nil || at(r["finishedAt"]).IsZero() || t.Before(at(r["finishedAt"])) ||
		(r["reason"] != "Verified" && r["reason"] != "NoChanges") {
		return "Unknown"
	}
	switch d["source"] {
	case "Reconcile":
		if d["evidenceUID"] == r["workflowUID"] && d["state"] == "InSync" && st["driftPending"] != true {
			return "InSync"
		}
	case "Check":
		q := obj(st["check"])
		if str(q["resolutionHash"]) == "" || q["resolutionHash"] != obj(st["capabilities"])["resolutionHash"] || !at(q["finishedAt"]).Equal(t) || q["uid"] != d["evidenceUID"] || q["baseWorkflowUID"] != r["workflowUID"] ||
			!ex.ValidOpaque(str(q["workflowUID"])) || q["phase"] != "Succeeded" || q["closure"] != "Confirmed" ||
			at(q["finishedAt"]).IsZero() || t.Before(at(q["finishedAt"])) {
			return "Unknown"
		}
		if q["reason"] == "ChangesDetected" && d["state"] == "Detected" {
			return "Detected"
		}
		if q["reason"] == "NoChanges" && d["state"] == "InSync" {
			return "InSync"
		}
	}
	return "Unknown"
}

// Project is deterministic for a given observation and gate validity. Avoid a
// ticking timestamp here: an unchanged snapshot must not cause another CAS.
func Project(s *unstructured.Unstructured, now time.Time) Data {
	v := Unknown()
	st := obj(s.Object["status"])
	c := current(s, st)
	if c == nil {
		if st["observedGeneration"] != nil && st["observedGeneration"] != s.GetGeneration() {
			v["evidence"] = "Stale"
		}
		return v
	}
	v["evidence"] = "Current"
	v["stackUID"], v["observedGeneration"] = string(s.GetUID()), s.GetGeneration()
	r := obj(st["execution"])
	kind, reason := str(c["type"]), Reason(str(c["reason"]))
	v["reason"] = reason
	valid := bound(s, r)
	if valid {
		details(s, st, r, v, now)
		v["sequence"], v["workflowUID"] = r["sequence"], r["workflowUID"]
		v["approval"], v["delivery"] = decision(s, r, now)
		v["drift"] = observed(s, st, r, c, now)
		if v["drift"] == "Detected" {
			v["driftCondition"] = "DriftDetected"
		}
		switch r["phase"] {
		case "Pending", "Running", "Waiting", "AuthorizationRequested", "Applying", "Succeeded", "Failed", "Blocked", "Cancelled":
			v["phase"] = r["phase"]
		}
		if r["closure"] == "Active" && r["finishedAt"] == nil && r["observationEndedAt"] == nil {
			v["closure"] = "Active"
		}
		if r["closure"] == "Confirmed" && !at(r["finishedAt"]).IsZero() && !at(r["finishedAt"]).After(now) && r["observationEndedAt"] == nil {
			v["closure"] = "Confirmed"
		}
	} else if len(r) == 0 {
		v["approval"], v["delivery"] = "NotApplicable", "NotApplicable"
	} else if r["workflowUID"] != nil {
		v["evidence"] = "Stale"
	}
	set := func(state, owner, action string) Data {
		v["status"], v["owner"], v["nextAction"] = state, owner, action
		return v
	}
	if reason == "OutcomeUncertain" || r["reason"] == "OutcomeUncertain" || (st["claim"] != nil && (reason == "ExecutionMissing" || r["observationEndedAt"] != nil || kind == "Failed" || kind == "ReconcileBlocked")) {
		v["effect"] = "Uncertain"
		return set("Blocked", "Operator", "Verify outcome")
	}
	if reason == "RetryScheduled" && valid && st["claim"] == nil {
		return set("Queued", "Controller", "Wait")
	}
	if reason == "Cancelled" && valid {
		return set("Cancelled", "Operator", "View logs")
	}
	if kind == "Failed" {
		if r["phase"] == "Cancelled" && valid {
			return set("Cancelled", "Operator", "View logs")
		}
		return set("Failed", "Operator", "View logs")
	}
	if kind == "ReconcileBlocked" {
		if reason == "DependencyBlocked" || reason == "DependencyCycle" || reason == "OutputReferenceChanged" {
			return set("Waiting for dependencies", "Operator", "Check dependency")
		}
		return set("Blocked", "Operator", "Verify outcome")
	}
	if reason == "Suspended" || obj(s.Object["spec"])["suspend"] == true {
		return set("Suspended", "Operator", "None")
	}
	if reason == "WaitingForDriftRemediationWindow" {
		return set("Waiting for window", "Controller", "Wait")
	}
	if reason == "DependencyBlocked" || reason == "DependencyCycle" || reason == "WaitingForDependencies" {
		return set("Waiting for dependencies", "Operator", "Check dependency")
	}
	if kind == "Idle" || reason == "MonitoringDisabled" {
		if valid && r["runRequest"] != nil && v["closure"] == "Confirmed" && v["phase"] == "Succeeded" && r["reason"] == "RunSucceeded" {
			switch r["requestResultReason"] {
			case "Verified", "NoChanges":
				v["effect"] = r["requestResultReason"]
			}
		}
		return set("Idle", "None", "None")
	}
	if kind == "ReconcilePending" || reason == "Scheduling" || reason == "Submitting" {
		return set("Queued", "Controller", "Wait")
	}
	if !valid {
		return v
	}
	if v["approval"] == "Invalid" || v["approval"] == "Decision changed" {
		v["reason"], v["review"] = "InvalidDecision", "Invalid"
		if v["approval"] == "Decision changed" {
			v["reason"] = "DecisionChanged"
		}
		return set("Blocked", "Operator", "Verify outcome")
	}
	if v["approval"] == "Pending" {
		return set("Awaiting approval", "Reviewer", "Review plan")
	}
	if v["phase"] == "Cancelled" {
		return set("Cancelled", "Operator", "View logs")
	}
	if v["closure"] == "Confirmed" && v["phase"] == "Succeeded" && (r["reason"] == "Verified" || r["reason"] == "NoChanges") {
		if kind == "Destroyed" && r["reason"] == "Verified" {
			v["effect"] = "Destroyed"
			return set("Destroyed", "None", "None")
		}
		if kind == "Ready" {
			if r["invalidContract"] == true || (st["claim"] != nil && v["authorization"] != "Claimed") {
				v["effect"] = "Uncertain"
				return set("Blocked", "Operator", "Verify outcome")
			}
			if v["drift"] == "Detected" {
				v["reason"] = "DriftDetected"
				return set("Blocked", "Operator", "Verify outcome")
			}
			v["effect"] = r["reason"]
			return set("Ready", "None", "None")
		}
	}
	if v["closure"] != "Active" {
		return v
	}
	switch kind {
	case "Reconciling", "ExecutionWaiting", "DriftDetected":
		switch v["phase"] {
		case "AuthorizationRequested":
			return set("Awaiting authorization", "Controller", "Wait")
		case "Applying":
			return set("Applying", "Workflow", "Wait")
		case "Pending":
			return set("Queued", "Controller", "Wait")
		}
		return set("Running", "Workflow", "Wait")
	}
	return v
}

// Reason bounds condition and metric labels at the same boundary.
func Reason(s string) string {
	switch s {
	case "Accepted", "Applying", "ApprovalClosed", "AuthorizationRequested",
		"AuthorizationRequired", "BacklogLimit", "Cancelled", "Cancelling",
		"ChangesDetected", "Checking", "ChildBlocked", "ChildFailed",
		"ClaimRecorded", "ClaimRejected", "DecisionChanged", "DependencyBlocked",
		"DependencyCycle", "DriftDetected", "EvidenceUnavailable", "ExecutionActive",
		"ExecutionBlocked", "ExecutionFailed", "ExecutionIdentityMismatch", "ExecutionMissing",
		"ExecutionNameConflict", "ExecutionUnconfirmed", "Expired", "ExternalChange",
		"GrantExpired", "IntegrationChanged", "InvalidConfiguration", "InvalidDecision",
		"InvalidDefinition", "InvalidExecution", "InvalidExecutionContract", "InvalidIntent",
		"InvalidNativePhase", "InvalidProgress", "InvalidSubscription", "LostReservation",
		"ManualApproval", "MonitoringDisabled", "NoChanges", "NotStarted",
		"NotTechnicalFailure", "OnDemandIdle", "OutcomeUncertain", "OutputReferenceChanged",
		"PreviousExecutionFinished", "QueueFull", "Queued", "ReadOnlyDrift",
		"RequestTooLarge", "Reserved", "RetriesExhausted", "RetryRequestExists",
		"RetryScheduled", "ReviewRequired", "RunRequestCompleted", "RunRequestPending",
		"RunRequired", "RunSucceeded", "Running", "Scheduling",
		"StackDeleting", "StackNotFound", "Stale", "StaleAttempt",
		"StaleCheckEvidence", "StaleSource", "StaleTarget", "Submitting",
		"Suspended", "TeardownBlocked", "UnknownWorkflow", "UnresolvedTarget",
		"UnsafeCheckIdentity", "UnsupportedIntegration", "UnsupportedTarget", "Unverified",
		"Verified", "Waiting", "WaitingForDependencies", "WaitingForDriftRemediationWindow",
		"WaitingForExecution", "WaitingForReady", "WindowHandshakeRequired":
		return s
	default:
		return "Unknown"
	}
}
