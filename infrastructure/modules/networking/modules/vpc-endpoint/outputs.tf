output "security_group_id" {
  description = "Security group ID for VPC endpoints."
  value       = local.any_interface_endpoint ? aws_security_group.vpc_endpoints.id : null
}
