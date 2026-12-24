terraform {
  required_version = ">= 1.11" # S3 state locking without DynamoDB

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # The bucket is created once by hand and passed to `terraform init` (docs/RUNBOOK.md).
  backend "s3" {
    key          = "lexa/terraform.tfstate"
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region
  default_tags { tags = { project = "lexa" } }
}
