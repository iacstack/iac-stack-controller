# A local parser check. No managed resources, providers or remote backend.
# Keep dynamic types so Terraform/OpenTofu cannot hide a string/number mix-up.
variable "label" {
  type    = any
  default = ""
}

variable "replicas" {
  type    = any
  default = 0
}

variable "enabled" {
  type    = any
  default = false
}

variable "tags" {
  type    = any
  default = {}
}

variable "settings" {
  type    = any
  default = {}
}

check "typed_inputs" {
  assert {
    condition = (
      startswith(jsonencode(var.label), "\"") &&
      can(regex("^[0-9]+$", jsonencode(var.replicas))) &&
      contains(["true", "false"], jsonencode(var.enabled)) &&
      startswith(jsonencode(var.tags), "{") &&
      startswith(jsonencode(var.settings), "{")
    )
    error_message = "Input types did not survive the tfvars round trip."
  }
}
