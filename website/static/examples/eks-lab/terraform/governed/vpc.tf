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

variable "account_id" { type = string }
variable "region" { type = string }
provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
}

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "5.19.0"

  name                          = "iacstack-opa-vpc"
  cidr                          = "10.90.0.0/24"
  create_igw                    = false
  enable_nat_gateway            = false
  manage_default_network_acl    = false
  manage_default_route_table    = false
  manage_default_security_group = false

  tags = {
    Project = "iacstack-lab"
    Purpose = "opa-aws"
  }
}

output "vpc_id" { value = module.vpc.vpc_id }