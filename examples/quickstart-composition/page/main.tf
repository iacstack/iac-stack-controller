resource "kubernetes_deployment_v1" "web" {
  metadata {
    name      = "iacstack-demo"
    namespace = local.ns
  }
  spec {
    replicas = 2
    selector {
      match_labels = { app = "iacstack-demo" }
    }
    template {
      metadata {
        labels = { app = "iacstack-demo" }
      }
      spec {
        automount_service_account_token = false
        container {
          name  = "web"
          image = "nginx:1.28-alpine"
          port {
            container_port = 80
          }
          readiness_probe {
            http_get {
              path = "/"
              port = 80
            }
            period_seconds = 2
          }
          volume_mount {
            name       = "page"
            mount_path = "/usr/share/nginx/html"
            read_only  = true
          }
        }
        volume {
          name = "page"
          config_map {
            name = kubernetes_config_map_v1.page.metadata[0].name
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "web" {
  metadata {
    name      = "iacstack-demo"
    namespace = local.ns
  }
  spec {
    selector = { app = "iacstack-demo" }
    port {
      port        = 80
      target_port = 80
    }
  }
}

resource "kubernetes_config_map_v1" "page" {
  metadata {
    name      = "iacstack-page"
    namespace = local.ns
  }
  data = {
    "index.html" = var.page
  }
}

locals {
  ns = "iacstack-quickstart"
}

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

variable "page" {
  type = string
}

output "endpoint" {
  value = "http://${kubernetes_service_v1.web.metadata[0].name}.${local.ns}.svc:80/"
}
