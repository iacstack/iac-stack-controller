package controller

import (
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
)

type attemptClosure struct {
	finished time.Time
	stopped  time.Time
}

func readClosure(run M) (attemptClosure, bool) {
	stamp := func(key string) (time.Time, bool) {
		raw, present := run[key]
		if !present {
			return time.Time{}, true
		}
		at, err := time.Parse(time.RFC3339Nano, str(raw))
		return at, err == nil && !at.IsZero()
	}
	finished, ok := stamp("finishedAt")
	stopped, valid := stamp("observationEndedAt")
	return attemptClosure{finished, stopped}, ok && valid && (finished.IsZero() || stopped.IsZero())
}

func confirmed(run M) bool {
	return run["closure"] == "Confirmed" && closure(run, "") == "Confirmed"
}

// A scheduler stop is not proof that the external operation ended.
func attemptEnd(run M) string {
	return fallback(str(run["finishedAt"]), str(run["observationEndedAt"]))
}

func closure(run M, reason string) string {
	evidence, valid := readClosure(run)
	if !valid || yes(run["invalidExecution"]) || reason == "ExecutionMissing" || reason == "InvalidExecution" || run["reason"] == "ExecutionMissing" || run["reason"] == "OutcomeUncertain" || !evidence.stopped.IsZero() {
		return "Unknown"
	}
	if !evidence.finished.IsZero() {
		if !ex.ValidOpaque(str(run["workflowUID"])) {
			return "Unknown"
		}
		return "Confirmed"
	}
	return "Active"
}

func requestClosure(run, status M) {
	state := closure(run, "")
	if saved, ok := run["closure"]; ok && saved != state {
		state = "Unknown"
	}
	status["closure"] = state
	if state != "Confirmed" {
		delete(status, "finishedAt")
	}
}
