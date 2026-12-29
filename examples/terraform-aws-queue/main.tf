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

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
}

resource "aws_sqs_queue" "example" {
  name_prefix             = "iacstack-example-"
  sqs_managed_sse_enabled = true

  tags = {
    Project = "iacstack-lab"
    Purpose = "queue-example"
  }
}

output "queue_url" {
  value = aws_sqs_queue.example.url
}
