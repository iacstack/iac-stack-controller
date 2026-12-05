package iacstack_modules.pci

import rego.v1

# Illustrative profile; not a PCI compliance claim. This rule adds a gate
# but does not grant coverage for any resource on its own.
changes := object.get(input.byType, "aws_instance", [])

default result := {"decision": "NotApplicable", "covered": []}

result := {"decision": "RequireApproval", "covered": []} if {
	count(changes) > 0
}
