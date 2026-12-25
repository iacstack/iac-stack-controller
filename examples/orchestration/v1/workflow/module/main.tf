variable "label" { type = string }
variable "enabled" { type = bool }
variable "size" { type = number }
resource "terraform_data" "example" {
  input = { label = var.label, enabled = var.enabled, size = var.size }
}
