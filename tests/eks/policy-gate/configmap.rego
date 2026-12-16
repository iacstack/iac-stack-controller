package homologation.configmap

# Synthetic findings only. This does not test production security coverage.
check := [observation |
	some change in object.get(input, "resource_changes", [])
	change.mode == "managed"
	change.type == "kubernetes_config_map_v1"
	change.change.actions != ["no-op"]
	change.change.actions != ["delete"]
	observation := classify(change)
]

classify(change) := {"resource_address": change.address, "status": "fail", "message": "Synthetic prohibited value."} if {
	change.change.after.data.message == "deny-me"
} else := {"resource_address": change.address, "status": "pass"} if {
	is_string(change.change.after.data.message)
} else := {"resource_address": change.address, "status": "indeterminate", "message": "The fixture value could not be established."}
