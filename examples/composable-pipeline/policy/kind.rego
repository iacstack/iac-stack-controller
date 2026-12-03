package iacstack_modules.kind

import rego.v1

# Only the ConfigMap that the disposable Kind recipe manages is in scope.
changes := object.get(input.byType, "kubernetes_config_map_v1", [])

default result := {"decision": "NotApplicable", "covered": []}

unsafe if {
	some c in changes
	c.address != "kubernetes_config_map_v1.example"
}

unsafe if {
	some c in changes
	is_object(c.change.after)
	object.get(c.change.after, ["data", "message"], "") == "deny-me"
}

requires_review if {
	some c in changes
	is_object(c.change.after)
	object.get(c.change.after, ["data", "message"], "") == "review-me"
}

result := {"decision": "Deny", "covered": []} if {
	unsafe
} else := {"decision": "RequireApproval", "covered": [c.address | some c in changes]} if {
	requires_review
} else := {"decision": "AutoApply", "covered": [c.address | some c in changes]} if {
	count(changes) > 0
}
