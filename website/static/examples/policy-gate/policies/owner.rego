package configuration.owner
import rego.v1

# Example team rule: every planned ConfigMap must have an owner.
# It is not a general security baseline or an AWS control.
check := [outcome(rc) |
  some rc in input.resource_changes
  rc.mode == "managed"
  rc.type == "kubernetes_config_map_v1"
  rc.change.actions != ["delete"]
]
outcome(rc) := {"resource_address":rc.address,"status":"pass"} if {
  owner := object.get(rc.change.after.metadata[0].labels, "owner", "")
  is_string(owner)
  trim_space(owner) != ""
} else := {"resource_address":rc.address,"status":"fail","message":"Set a non-empty owner label before changing this ConfigMap."}
