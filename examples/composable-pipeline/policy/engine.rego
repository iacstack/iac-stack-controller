package iacstack.engine

import rego.v1

profile_catalog := data.iacstack_profiles

valid_profiles if {
	is_array(input.profiles)
	count(input.profiles) > 0
	every p in input.profiles {
		is_string(p)
		is_array(profile_catalog[p])
		count(profile_catalog[p]) > 0
	}
}

selected := {module_name |
	some p in input.profiles
	some module_name in profile_catalog[p]
}

module_result(name) := r if {
	r := data.iacstack_modules[name].result
	r.decision in {"AutoApply", "RequireApproval", "Deny", "NotApplicable", "Error"}
	is_array(r.covered)
	every address in r.covered {
		is_string(address)
	}
	r.decision != "NotApplicable"
} else := r if {
	r := data.iacstack_modules[name].result
	r.decision == "NotApplicable"
	r.covered == []
} else := {"decision": "Error", "covered": []}

results := {name: module_result(name) | some name in selected}

has(decision) if {
	some r in results
	r.decision == decision
}

covered := {address |
	some r in results
	r.decision in {"AutoApply", "RequireApproval"}
	some address in r.covered
}

uncovered := {c.address | some c in input.changes} - covered

# Profiles never change the saved plan. Only the workflow consumes this decision.
gate := "Error" if {
	not valid_profiles
} else := "Error" if {
	not valid_input
} else := "Error" if {
	has("Error")
} else := "Deny" if {
	has("Deny")
} else := "NoChanges" if {
	input.exitCode == 0
	count(input.changes) == 0
} else := "Deny" if {
	count(uncovered) > 0
} else := "RequireApproval" if {
	has("RequireApproval")
} else := "AutoApply" if {
	has("AutoApply")
} else := "Deny"

valid_input if {
	input.operation in {"apply", "destroy"}
	input.exitCode in {0, 2}
	is_array(input.changes)
	is_object(input.byType)
	every c in input.changes {
		is_string(c.address)
		is_string(c.type)
		is_array(c.change.actions)
		c in input.byType[c.type]
	}
}
