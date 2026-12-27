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
    "index.html" = <<-HTML
      <!doctype html><html lang="en"><meta charset="utf-8"><title>IaC Stack | NGINX</title>
      <style>
      body{margin:0;background:radial-gradient(ellipse at top right,#124963,#06172d 72%);color:#eff8ff;font:32px Arial;display:grid;place-items:center;height:100vh}
      main{width:80%}small{color:#64e9ce;letter-spacing:4px;font:bold 25px monospace}
      h1{font-size:96px;letter-spacing:-4px;margin:48px 0 28px}p{color:#b8d3e7;font-size:40px}
      b{color:#64e9ce}footer{border-top:1px solid #46718a;margin-top:100px;padding-top:30px;font:28px monospace}
      </style>
      <main><small>IaC STACK &nbsp; / &nbsp; QUICKSTART</small>
      <h1>Infrastructure successfully<br>provisioned<b>.</b></h1>
      <p>Managed by <b>Terraform</b></p>
      <footer>NGINX &nbsp; / &nbsp; Kubernetes &nbsp; / &nbsp; Kind</footer></main></html>
    HTML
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

