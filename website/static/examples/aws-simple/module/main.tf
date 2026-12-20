terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.37"
    }
  }

  backend "s3" {
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region
}

module "ec2" {
  source  = "terraform-aws-modules/ec2-instance/aws"
  version = "6.4.1"

  name          = var.name
  ami           = var.ami_id
  instance_type = var.instance_type
  subnet_id     = var.subnet_id

  associate_public_ip_address   = false
  create_iam_instance_profile   = false
  create_security_group         = true
  security_group_ingress_rules  = {}
  security_group_egress_rules   = {}

  metadata_options = {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device = {
    encrypted             = true
    delete_on_termination = true
  }

  tags = {
    ManagedBy = "iacstack"
    Example   = "aws-simple"
  }
}

output "instance_id" {
  value = module.ec2.id
}
