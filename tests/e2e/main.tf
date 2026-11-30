terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "= 2.38.0"
    }
  }
  backend "kubernetes" {
    in_cluster_config = true
  }
}

provider "kubernetes" {}

variable "slot" {
  type = string
}

variable "namespace" {
  type = string
}

variable "cidr" {
  type = string
}

variable "config_root" {
  type = string
  default = ""
}

variable "name_suffix" {
  type    = string
  default = ""
}

resource "kubernetes_config_map_v1" "network" {
  metadata {
    name      = "${var.slot}${var.name_suffix}"
    namespace = var.namespace
  }
  data = {
    "network.json" = jsonencode({ vpc = { cidr = var.cidr } })
  }
}

variable "second" {
  type    = bool
  default = false
}

resource "kubernetes_config_map_v1" "second" {
  count = var.second ? 1 : 0

  metadata {
    name      = "${var.slot}-second"
    namespace = var.namespace
  }
  data = {
    owner = "opentofu"
  }

  depends_on = [kubernetes_config_map_v1.network]
}
