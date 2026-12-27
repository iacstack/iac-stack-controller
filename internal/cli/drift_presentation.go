package cli

import (
	"encoding/json"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"time"
)

// Display-only classifications. Neither one feeds operator decisions or the
// existing JSON state/filters. InSync requires positively bound observation
// evidence, not the negation of a historical condition.
func executionPresentation(row fleetRow, s fleetStack) string {
	if row.ConditionCurrent != nil && !*row.ConditionCurrent {
		return "Unknown"
	}
	switch row.State {
	case "approval":
		return "Awaiting approval"
	case "ready":
		return "Ready"
	case "running":
		switch s.Status.Execution.Phase {
		case "Applying":
			return "Applying"
		case "AuthorizationRequested":
			return "Awaiting authorization"
		case "Pending":
			return "Pending"
		}
		return "Running"
	case "waiting":
		return "Waiting"
	case "pending":
		return "Pending"
	case "suspended":
		return "Suspended"
	case "drift":
		if s.Status.Execution.Workflow != "" && s.Status.Execution.FinishedAt == "" && !recordedObservationEnd(s.Status.Execution.ObservationEndedAt) {
			return "Running"
		}
		return "Unknown"
	case "idle":
		return "Idle"
	case "failed":
		return "Failed"
	case "blocked":
		return "Blocked"
	case "destroyed":
		return "Destroyed"
	default:
		return "Unknown"
	}
}

func driftPresentation(row fleetRow, s fleetStack, now time.Time) string {
	run := s.Status.Execution
	current := row.ConditionCurrent != nil && *row.ConditionCurrent
	active := run.Workflow != "" && run.FinishedAt == "" && !recordedObservationEnd(run.ObservationEndedAt)
	individual := len(run.RunRequest) > 0 && string(run.RunRequest) != "null"
	if row.DriftPending != nil && *row.DriftPending {
		return "Outstanding"
	}
	if current && row.Condition == "DriftDetected" && !individual {
		return "Outstanding"
	}
	if current && active && string(run.Drift) == "true" && !individual {
		return "Outstanding"
	}
	var observation driftObservationView
	if json.Unmarshal(s.Status.DriftObservation, &observation) != nil || observation.Version != "v1" || observation.StackUID != s.Metadata.UID ||
		!execution.ValidOpaque(observation.StackUID) || !execution.ValidOpaque(observation.EvidenceUID) ||
		observation.ObservedGeneration <= 0 || observation.ObservedGeneration != s.Metadata.Generation ||
		observation.Reason != "Confirmed" {
		return "Unknown"
	}
	observed, err := time.Parse(time.RFC3339Nano, observation.LastObservedAt)
	if err != nil || observed.IsZero() || observed.After(now) {
		return "Unknown"
	}
	if observation.Source != "Reconcile" && observation.Source != "Check" {
		return "Unknown"
	}
	if observation.State == "Detected" {
		return "Outstanding"
	}
	if observation.State != "InSync" || !current || row.State != "ready" || active || run.Closure != "Confirmed" {
		return "Unknown"
	}
	switch observation.Source {
	case "Reconcile":
		if !individual && observation.EvidenceUID == run.WorkflowUID && run.Intent.UID == s.Metadata.UID && run.Sequence > 0 &&
			run.Phase == "Succeeded" && (run.Reason == "Verified" || run.Reason == "NoChanges") && coversFinish(observed, run.FinishedAt) {
			return "InSync"
		}
	case "Check":
		receipt := s.Status.Check
		if receipt != nil && receipt.UID == observation.EvidenceUID && execution.ValidOpaque(receipt.WorkflowUID) &&
			receipt.Phase == "Succeeded" && receipt.Reason == "NoChanges" && receipt.Closure == "Confirmed" && coversFinish(observed, receipt.FinishedAt) {
			return "InSync"
		}
	}
	return "Unknown"
}

func coversFinish(observed time.Time, raw string) bool {
	finished, err := time.Parse(time.RFC3339Nano, raw)
	return err == nil && !finished.IsZero() && !observed.Before(finished)
}

func recordedObservationEnd(raw json.RawMessage) bool {
	var s string
	if json.Unmarshal(raw, &s) != nil || s == "" {
		return false
	}
	at, err := time.Parse(time.RFC3339Nano, s)
	return err == nil && !at.IsZero()
}
