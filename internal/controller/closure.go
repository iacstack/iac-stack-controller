package controller

// A scheduler stop is not proof that the external operation ended.
func attemptEnd(run M) string {
	return fallback(str(run["finishedAt"]), str(run["observationEndedAt"]))
}

func closure(run M, reason string) string {
	if yes(run["invalidExecution"]) || reason == "ExecutionMissing" || reason == "InvalidExecution" || run["reason"] == "ExecutionMissing" || run["reason"] == "OutcomeUncertain" || run["observationEndedAt"] != nil {
		return "Unknown"
	}
	if run["finishedAt"] != nil {
		if str(run["workflowUID"]) == "" {
			return "Unknown"
		}
		return "Confirmed"
	}
	return "Active"
}

func requestClosure(run, status M) {
	state := str(run["closure"])
	if state == "" {
		state = closure(run, "")
	}
	status["closure"] = state
	if state == "Unknown" && (run["finishedAt"] == nil || run["reason"] == "ExecutionMissing" || run["reason"] == "OutcomeUncertain") {
		delete(status, "finishedAt")
	}
}
