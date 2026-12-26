terraform {
  required_version = ">= 1.10"

  backend "local" {}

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
  source = "git::https://github.com/terraform-aws-modules/terraform-aws-security-group.git?ref=c0d92f59e818140e025e33d1765e57787eb77e22"

  name            = "iacstack-lab-manual-sg"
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