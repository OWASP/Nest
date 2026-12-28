output "bootstrap_role_arns" {
  description = "The ARNs of the per-environment roles assumed by the CI/CD bootstrap job."
  value       = { for env, role in aws_iam_role.bootstrap : env => role.arn }
}

output "github_oidc_provider_arn" {
  description = "The ARN of the account's GitHub Actions OIDC provider."
  value       = one(aws_iam_openid_connect_provider.github[*].arn)
}

output "kms_key_aliases" {
  description = "The aliases of the per-environment KMS keys for OpenTofu state encryption."
  value       = { for env, kms in module.kms : env => kms.key_alias }
}

output "kms_key_arns" {
  description = "The ARNs of the per-environment KMS keys for OpenTofu state encryption."
  value       = { for env, kms in module.kms : env => kms.key_arn }
}

output "state_bucket_names" {
  description = "The names of the S3 buckets for OpenTofu state: one per environment, `bootstrap-<environment>` for each environment's bootstrap state and `meta` for this stack's own state."
  value       = { for env, bucket in aws_s3_bucket.state : env => bucket.bucket }
}
