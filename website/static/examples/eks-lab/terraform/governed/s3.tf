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

variable "bucket_name" { type = string }
variable "public_requested" { type = bool }

module "bucket" {
  source  = "terraform-aws-modules/s3-bucket/aws"
  version = "4.1.2"

  bucket                  = var.bucket_name
  block_public_acls       = !var.public_requested
  ignore_public_acls      = !var.public_requested
  block_public_policy     = !var.public_requested
  restrict_public_buckets = !var.public_requested
  attach_policy           = var.public_requested
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = "*"
      Action    = "s3:GetObject"
      Resource  = "arn:aws:s3:::${var.bucket_name}/*"
    }]
  })

  tags = {
    Project = "iacstack-lab"
    Purpose = "opa-aws"
  }
}
