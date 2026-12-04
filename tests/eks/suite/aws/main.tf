terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 5.100.0"
    }
  }
}

provider "aws" {}

variable "stack_name" {
  type = string
}

variable "message" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "test_run" {
  type = string
}

variable "lab_session" {
  type = string
}

resource "aws_security_group" "fixture" {
  name        = "iacstack-e2e-${var.test_run}-${var.stack_name}"
  description = "Disposable EKS homologation, no permitted traffic"
  vpc_id      = var.vpc_id

  ingress = []
  egress  = []

  tags = {
    IaCStackLab     = "eks-e2e"
    IaCStackSession = var.lab_session
    IaCStackTestRun = var.test_run
    IaCStackStack   = var.stack_name
    Message         = var.message
  }
}
