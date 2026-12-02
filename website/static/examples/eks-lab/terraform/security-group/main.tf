terraform {
  required_version = ">= 1.10"

  backend "s3" {}

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 5.89.0"
    }
  }
}

variable "account_id" {
  type = string
}

variable "region" {
  type = string
}

variable "vpc_id" {
  type = string
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
}

module "security_group" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "4.13.0"

  name            = "iacstack-lab-sg"
  description     = "Disposable IaCStack validation security group"
  vpc_id          = var.vpc_id
  use_name_prefix = false

  tags = {
    Project = "iacstack-lab"
    Purpose = "aws-sg-validation"
  }
}

output "security_group_id" {
  value = module.security_group.security_group_id
}