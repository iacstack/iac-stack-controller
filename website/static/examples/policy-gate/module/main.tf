terraform {
  required_providers {
    kubernetes = { source = "hashicorp/kubernetes", version = "= 2.38.0" }
  }
  backend "kubernetes" { in_cluster_config = true }
}
provider "kubernetes" {
  host = "https://kubernetes.default.svc"
  token = file("/var/run/secrets/kubernetes.io/serviceaccount/token")
  cluster_ca_certificate = file("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
}
variable "stack_name" { type = string }
variable "message" { type = string }
variable "owner" { type = string }
resource "kubernetes_config_map_v1" "configuration" {
  metadata {
    name = var.stack_name
    namespace = "infrastructure"
    labels = { owner = var.owner }
  }
  data = { message = var.message }
}
