output "public_ip" {
  description = "Create a DNS A record for the domain with this address."
  value       = aws_eip.server.public_ip
}

output "github_variables" {
  description = "Repository variables for .github/workflows/deploy.yml."
  value = {
    AWS_DEPLOY_ROLE = aws_iam_role.deploy.arn
    AWS_REGION      = var.region
    INSTANCE_ID     = aws_instance.server.id
    DOMAIN          = var.domain
  }
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.bucket
}
