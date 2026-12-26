terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "= 2.38.0"
    }
  }

  backend "kubernetes" {
    in_cluster_config = true
    namespace         = "iacstack-quickstart"
  }
}

provider "kubernetes" {}

variable "stack_name" {
  type = string
}

variable "message" {
  type = string
}

resource "kubernetes_service_account_v1" "example" {
  metadata {
    name      = var.stack_name
    namespace = "iacstack-quickstart"
    annotations = {
      message = var.message
    }
  }

  automount_service_account_token = false
}
