output "backend_secret_arns" {
  depends_on = [
    aws_secretsmanager_secret_version.django_secret_key,
    aws_secretsmanager_secret_version.external_runtime,
  ]
  description = "Map of backend credential names to Secrets Manager ARNs."
  value = merge(
    { DJANGO_SECRET_KEY = aws_secretsmanager_secret.django_secret_key.arn },
    { for name in keys(local.backend_external_secrets) : name => aws_secretsmanager_secret.external_runtime[name].arn }
  )
}

output "frontend_secret_arns" {
  depends_on = [
    aws_secretsmanager_secret_version.external_runtime,
    aws_secretsmanager_secret_version.nextauth_secret,
  ]
  description = "Map of frontend credential names to Secrets Manager ARNs."
  value = merge(
    { NEXTAUTH_SECRET = aws_secretsmanager_secret.nextauth_secret.arn },
    { for name in keys(local.frontend_external_secrets) : name => aws_secretsmanager_secret.external_runtime[name].arn }
  )
}
