package iacstack_modules.storage

import rego.v1

changes := object.get(input.byType, "aws_ebs_volume", [])

default result := {"decision": "NotApplicable", "covered": []}

unsafe if {
	some c in changes
	c.change.actions != ["delete"]
	object.get(c.change.after, "encrypted", null) != true
}

result := {"decision": "Deny", "covered": []} if {
	unsafe
} else := {"decision": "AutoApply", "covered": [c.address | some c in changes]} if {
	count(changes) > 0
}
