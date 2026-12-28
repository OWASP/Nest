output "ecr_repository_arn" {
  description = "The ARN of the ECR repository."
  value       = local.ecr_repository_arn
}

output "ecr_repository_url" {
  description = "The URL of the ECR repository."
  value       = local.ecr_repository_url
}

output "ecs_cluster_arn" {
  description = "The ARN of the ECS cluster."
  value       = aws_ecs_cluster.main.arn
}

output "ecs_cluster_name" {
  description = "The name of the ECS cluster."
  value       = aws_ecs_cluster.main.name
}

output "ecs_service_name" {
  description = "The name of the ECS service."
  value       = aws_ecs_service.main.name
}
