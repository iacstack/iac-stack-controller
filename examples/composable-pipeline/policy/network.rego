package iacstack_modules.network

import rego.v1

changes := object.get(input.byType, "aws_subnet", [])

default result := {"decision": "NotApplicable", "covered": []}

unsafe if {
	some c in changes
	c.change.actions != ["delete"]
	object.get(c.change.after, "map_public_ip_on_launch", null) != false
}

result := {"decision": "Deny", "covered": []} if {
	unsafe
} else := {"decision": "AutoApply", "covered": [c.address | some c in changes]} if {
	count(changes) > 0
}
