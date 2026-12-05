package iacstack_modules.common

import rego.v1

default result := {"decision": "NotApplicable", "covered": []}

result := {"decision": "RequireApproval", "covered": []} if {
	input.operation == "destroy"
	count(input.changes) > 0
}
