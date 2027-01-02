terraform {
  backend "local" {}
}

variable "endpoint" {
  type = string
  validation {
    condition     = var.endpoint == "http://iacstack-demo.iacstack-quickstart.svc:80/"
    error_message = "Use only the lab Service."
  }
}

variable "expected" {
  type = string
  validation {
    condition     = contains(["Hello", "Ola"], var.expected)
    error_message = "Choose a greeting from the catalog."
  }
}

resource "terraform_data" "health" {
  triggers_replace = [var.endpoint, var.expected, filesha256("${path.module}/check.py")]

  provisioner "local-exec" {
    command = "python3 check.py"
    environment = {
      ENDPOINT = var.endpoint
      EXPECTED = var.expected
    }
  }
}
