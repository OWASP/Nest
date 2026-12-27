output "arn" {
  description = "The ARN of the S3 bucket."
  value       = aws_s3_bucket.this.arn
}

output "bucket" {
  description = "The ARN, name, and ID of the S3 bucket."
  value = {
    arn    = aws_s3_bucket.this.arn
    bucket = aws_s3_bucket.this.bucket
    id     = aws_s3_bucket.this.id
  }
}

output "server_side_encryption_configuration" {
  description = "The server-side encryption rules for the S3 bucket."
  value = {
    rule = aws_s3_bucket_server_side_encryption_configuration.this.rule
  }
}
