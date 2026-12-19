output "terraform_role_arn" {
  description = "The ARN of the OpenTofu IAM role."
  value       = aws_iam_role.terraform.arn
}
