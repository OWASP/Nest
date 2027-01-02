variable "aws_region" {
  description = "The AWS region."
  type        = string
}

variable "common_tags" {
  description = "A map of common tags to apply to all resources."
  type        = map(string)
  default     = {}
}

variable "container_secrets_refs" {
  description = "Map of environment variable names to SSM and Secrets Manager references."
  type        = map(string)
  default     = {}
}

variable "crp_recalculate_scores_task_cpu" {
  description = "The CPU for the CRP recalculate-scores task."
  type        = string
  default     = "256"
}

variable "crp_recalculate_scores_task_memory" {
  description = "The memory for the CRP recalculate-scores task."
  type        = string
  default     = "1024"
}

variable "create_snapshot_task_cpu" {
  description = "The CPU for the create-snapshot task."
  type        = string
  default     = "256"
}

variable "create_snapshot_task_memory" {
  description = "The memory for the create-snapshot task."
  type        = string
  default     = "1024"
}

variable "ecr_repository_arn" {
  description = "The ARN of the ECR repository for the backend image."
  type        = string
}

variable "ecr_repository_url" {
  description = "The URL of the ECR repository for the backend image."
  type        = string
}

variable "ecs_sg_id" {
  description = "The ID of the security group for the ECS tasks."
  type        = string
}

variable "enable_cron_tasks" {
  description = "Whether to enable scheduled cron tasks."
  type        = bool
}

variable "environment" {
  description = "The environment (e.g., staging, production)."
  type        = string
}

variable "fixtures_read_only_policy_arn" {
  description = "The ARN of the fixtures read-only IAM policy."
  type        = string
}

variable "fixtures_bucket_name" {
  description = "The name of the S3 bucket for fixtures."
  type        = string
}

variable "image_tag" {
  description = "The Docker image tag to use for ECS tasks."
  type        = string
}

variable "index_data_task_cpu" {
  description = "The CPU for the index-data task."
  type        = string
  default     = "1024"
}

variable "index_data_task_memory" {
  description = "The memory for the index-data task."
  type        = string
  default     = "2048"
}

variable "kms_key_arn" {
  description = "The ARN of the KMS key."
  type        = string
}

variable "load_data_task_cpu" {
  description = "The CPU for the load-data task."
  type        = string
  default     = "512"
}

variable "load_data_task_memory" {
  description = "The memory for the load-data task."
  type        = string
  default     = "4096"
}

variable "mentorship_sync_modules_data_task_cpu" {
  description = "The CPU for the mentorship-sync-modules-data task."
  type        = string
  default     = "256"
}

variable "mentorship_sync_modules_data_task_memory" {
  description = "The memory for the mentorship-sync-modules-data task."
  type        = string
  default     = "2048"
}

variable "migrate_task_cpu" {
  description = "The CPU for the migrate task."
  type        = string
  default     = "256"
}

variable "migrate_task_memory" {
  description = "The memory for the migrate task."
  type        = string
  default     = "1024"
}

variable "permissions_boundary_arn" {
  description = "The ARN of the permissions boundary to set on the IAM roles."
  type        = string
  default     = null
}

variable "private_subnet_ids" {
  description = "Private subnet IDs for ECS tasks."
  type        = list(string)

  validation {
    condition     = length(var.private_subnet_ids) > 0
    error_message = "private_subnet_ids must contain at least one subnet."
  }
}

variable "project_name" {
  description = "The name of the project."
  type        = string
}

variable "secret_arns" {
  description = "Secrets Manager ARNs the tasks execution role may read."
  type        = set(string)
  default     = []
}

variable "sync_data_task_cpu" {
  description = "The CPU for the sync-data task."
  type        = string
  default     = "256"
}

variable "sync_data_task_memory" {
  description = "The memory for the sync-data task."
  type        = string
  default     = "1024"
}

variable "slack_sync_data_task_cpu" {
  description = "The CPU for the slack-sync-data scheduled task."
  type        = string
  default     = "1024"
}

variable "slack_sync_data_task_memory" {
  description = "The memory for the slack-sync-data scheduled task."
  type        = string
  default     = "2048"
}

variable "use_fargate_spot" {
  description = "Whether to use Fargate Spot capacity provider for cost savings."
  type        = bool
  default     = false
}

variable "update_project_health_metrics_task_cpu" {
  description = "The CPU for the update-project-health-metrics task."
  type        = string
  default     = "256"
}

variable "update_project_health_metrics_task_memory" {
  description = "The memory for the update-project-health-metrics task."
  type        = string
  default     = "1024"
}

variable "update_project_health_scores_task_cpu" {
  description = "The CPU for the update-project-health-scores task."
  type        = string
  default     = "256"
}

variable "update_project_health_scores_task_memory" {
  description = "The memory for the update-project-health-scores task."
  type        = string
  default     = "1024"
}
