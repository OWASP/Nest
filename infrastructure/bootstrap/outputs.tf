output "permissions_boundary_arn" {
  description = "The ARN of the permissions boundary every role created by the OpenTofu role must carry."
  value       = aws_iam_policy.permissions_boundary.arn
}

output "terraform_role_arn" {
  description = "The ARN of the OpenTofu IAM role."
  value       = aws_iam_role.terraform.arn
}
