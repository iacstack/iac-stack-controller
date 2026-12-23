package controller

import "testing"

func TestInvalidReplacementConfigurationStillCompletesTheReservedRequest(t *testing.T) {
	for _, claimed := range []bool{false, true} {
		t.Run(map[bool]string{false: "before-claim", true: "after-claim"}[claimed], func(t *testing.T) {
			r, _ := demandFixture(t)
			submitIndividual(t, r, "operation", M{"instance_id": "local-b"})
			tick(t, r, 3)
			if claimed {
				grantAndClaim(t, r)
			} else {
				workflowStatus(t, r, "Running", "Waiting", "", "")
			}
			change(t, r, "allowedOverrides", M{"instance_id": M{"pattern": "["}})
			tick(t, r, 2)
			if claimed {
				workflowStatus(t, r, "Succeeded", "", "Verified", "hash")
			} else {
				workflowStatus(t, r, "Failed", "", "", "")
			}
			tick(t, r, 3)
			expected := "Cancelled"
			if claimed {
				expected = "Succeeded"
			}
			if individualPhase(t, r, "operation") != expected || str(getRun(t, r)["finishedAt"]) == "" {
				t.Fatal("invalid new definition stranded the reserved request", getIndividual(t, r, "operation"), getRun(t, r))
			}
			if num(getRun(t, r)["sequence"]) != 1 || conditionTrue(getStack(t, r), "Ready") {
				t.Fatal("invalid replacement launched or verified a new intention")
			}
		})
	}
}
