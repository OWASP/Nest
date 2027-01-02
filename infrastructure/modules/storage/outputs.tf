output "fixtures_read_only_policy_arn" {
  description = "The ARN of the fixtures read-only IAM policy."
  value       = aws_iam_policy.fixtures_read_only.arn
}

output "fixtures_s3_bucket_arn" {
  description = "The ARN of the S3 bucket for fixtures."
  value       = module.fixtures_bucket.arn
}

output "fixtures_s3_bucket_name" {
  description = "The name of the S3 bucket for fixtures."
  value       = module.fixtures_bucket.bucket.id
}

output "shared_data_bucket_name" {
  description = "The name of the global shared public data S3 bucket (e.g. nest.dump)."
  value       = var.create_shared_data_bucket ? module.shared_data_bucket.bucket_id : null
}

output "static_read_write_policy_arn" {
  description = "The ARN of the static files read/write IAM policy."
  value       = aws_iam_policy.static_read_write.arn
}

output "static_s3_bucket_name" {
  description = "The name of the S3 bucket for static files."
  value       = module.static_bucket.bucket.id
}
