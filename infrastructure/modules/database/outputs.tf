output "db_password_secret_arn" {
  depends_on  = [aws_secretsmanager_secret_version.django_db_password]
  description = "The ARN of the Django database password secret."
  value       = aws_secretsmanager_secret.django_db_password.arn
}

output "db_proxy_endpoint" {
  description = "The endpoint of the RDS proxy."
  value       = var.enable_rds_proxy ? aws_db_proxy.main[0].endpoint : aws_db_instance.main.address
}
