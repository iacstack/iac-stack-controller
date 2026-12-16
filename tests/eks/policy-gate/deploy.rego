package deploy

decision := {"action": "Deny", "reason": "A fixture policy blocked the change."} if {
	input.report.summary.findings_by_severity.high > 0
} else := {"action": "Deny", "reason": "Fixture evaluation was inconclusive."} if {
	input.report.summary.rules_indeterminate > 0
} else := {"action": "RequireApproval", "reason": "Deletes and replacements require review."} if {
	destructive
} else := {"action": "RequireApproval", "reason": "The configured advisory requests review."} if {
	input.report.advisory.recommendation == "warn"
} else := {"action": "Allow", "reason": "Covered ConfigMap creation in UAT."} if {
	input.context.environment == "uat"
	input.context.operation == "apply"
	count(changes) == 1
	input.report.advisory.recommendation == "pass"
	every change in changes {
		change.type == "kubernetes_config_map_v1"
		change.change.actions == ["create"]
		some check in input.report.checks
		check.rule_id == "test.disposable-configmap"
		some observation in check.observations
		observation.resource_address == change.address
		observation.status == "pass"
	}
} else := {"action": "RequireApproval", "reason": "Change is outside the automatic UAT path."}

changes := [change |
	some change in object.get(input.plan, "resource_changes", [])
	change.mode == "managed"
	change.change.actions != ["no-op"]
]

destructive if {
	input.context.operation == "destroy"
}
destructive if {
	some change in changes
	"delete" in change.change.actions
}
