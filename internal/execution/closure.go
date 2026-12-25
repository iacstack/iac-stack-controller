package execution

// AfterClaim resolves functional uncertainty independently of native closure.
// Only a verified effect can close an attempt that consumed the write claim.
func AfterClaim(applying bool, kind, reason string, phase Phase) (string, string, Phase) {
	if applying && kind != "Ready" && kind != "Destroyed" {
		return "ReconcileBlocked", "OutcomeUncertain", Blocked
	}
	return kind, reason, phase
}
