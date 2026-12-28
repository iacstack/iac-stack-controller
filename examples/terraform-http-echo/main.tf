terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "= 2.38.0"
    }
  }
  backend "local" {}
}

provider "kubernetes" {}

locals {
  namespace = "iacstack-quickstart"
  name      = "iacstack-echo"
  labels    = { app = local.name }
}

resource "kubernetes_deployment_v1" "echo" {
  metadata {
    name      = local.name
    namespace = local.namespace
  }
  spec {
    replicas = 1
    selector {
      match_labels = local.labels
    }
    template {
      metadata {
        labels = local.labels
      }
      spec {
        automount_service_account_token = false
        container {
          name  = "echo"
          image = "hashicorp/http-echo:1.0.0@sha256:fcb75f691c8b0414d670ae570240cbf95502cc18a9ba57e982ecac589760a186"
          args  = ["-text=Hello from Kind"]
          port {
            container_port = 5678
          }
          readiness_probe {
            http_get {
              path = "/"
              port = 5678
            }
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "echo" {
  metadata {
    name      = local.name
    namespace = local.namespace
  }
  spec {
    selector = local.labels
    port {
      port        = 80
      target_port = 5678
    }
  }
}
