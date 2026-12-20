variable "name" {
  type        = string
  description = "Name tag for the disposable EC2 instance."
  validation {
    condition     = length(var.name) >= 3 && length(var.name) <= 40 && can(regex("^[a-z0-9][a-z0-9-]*[a-z0-9]$", var.name))
    error_message = "Use a lowercase name of 3 to 40 letters, digits or hyphens."
  }
}

variable "region" {
  type        = string
  description = "AWS region containing the subnet and AMI."
  validation {
    condition     = can(regex("^[a-z]{2}(-[a-z0-9]+)+-[0-9]+$", var.region))
    error_message = "Supply a region code, such as us-east-1."
  }
}

variable "ami_id" {
  type        = string
  description = "AMI ID for this region and instance architecture."
  validation {
    condition     = can(regex("^ami-([0-9a-f]{8}|[0-9a-f]{17})$", var.ami_id))
    error_message = "Supply a valid AMI ID."
  }
}

variable "subnet_id" {
  type        = string
  description = "Existing subnet ID; use an approved sandbox subnet."
  validation {
    condition     = can(regex("^subnet-([0-9a-f]{8}|[0-9a-f]{17})$", var.subnet_id))
    error_message = "Supply a valid subnet ID."
  }
}

variable "instance_type" {
  type        = string
  description = "Small sandbox instance compatible with the chosen AMI."
  default     = "t3.micro"
}
