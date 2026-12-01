terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 5.89.0"
    }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "lab-access-key"
  secret_key                  = "lab-secret-key"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  skip_get_ec2_platforms      = true
}

variable "volume_size_gib" {
  type    = number
  default = 20
}

variable "volume_encrypted" {
  type    = bool
  default = false
}

resource "aws_ebs_volume" "review" {
  availability_zone = "us-east-1a"
  type              = "gp3"
  size              = var.volume_size_gib
  encrypted         = var.volume_encrypted
}
