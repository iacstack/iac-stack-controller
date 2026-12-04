terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "= 2.38.0"
    }
  }
}

provider "kubernetes" {}

variable "stack_name" {
  type = string
}

variable "message" {
  type = string
}

variable "e2e_namespace" {
  type = string
}

resource "kubernetes_config_map_v1" "first" {
  metadata {
    name      = var.stack_name
    namespace = var.e2e_namespace
  }
  data = {
    message = var.message
  }
}

# The fault window starts after the first live mutation and holds the second.
# No outside network or platform permissions are needed.
resource "terraform_data" "pause" {
  depends_on       = [kubernetes_config_map_v1.first]
  triggers_replace = var.message

  provisioner "local-exec" {
    command = var.message == "interrupt-middle" ? "sleep 300" : "true"
  }
}

resource "kubernetes_config_map_v1" "second" {
  depends_on = [terraform_data.pause]
  metadata {
    name      = "${var.stack_name}-second"
    namespace = var.e2e_namespace
  }
  data = {
    message = var.message
  }
}
