resource "aws_s3_bucket" "backups" {
  bucket_prefix = "lexa-backups-"
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket                  = aws_s3_bucket.backups.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "backups" { # an overwritten backup can still be recovered
  bucket = aws_s3_bucket.backups.id
  versioning_configuration { status = "Enabled" }
}

# Also the longest that a deleted document survives, in backups only.
resource "aws_s3_bucket_lifecycle_configuration" "backups" {
  bucket     = aws_s3_bucket.backups.id
  depends_on = [aws_s3_bucket_versioning.backups]
  rule {
    id     = "expire"
    status = "Enabled"
    filter {}
    expiration { days = 14 }
    noncurrent_version_expiration { noncurrent_days = 1 }
    abort_incomplete_multipart_upload { days_after_initiation = 1 }
  }
}
