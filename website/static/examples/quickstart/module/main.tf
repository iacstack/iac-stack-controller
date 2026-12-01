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

resource "kubernetes_config_map_v1" "example" {
  metadata {
    name      = var.stack_name
    namespace = "iacstack-quickstart"
  }

  data = {
    message = var.message
  }
}
