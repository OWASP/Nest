variable "aws_region" {
  description = "The AWS region to deploy resources in."
  type        = string
  default     = "us-east-2"
}

variable "environment" {
  description = "The environment to create OpenTofu roles for."
  type        = string

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be 'staging' or 'production'."
  }
}

variable "github_repository" {
  description = "The GitHub repository (owner/name) whose workflows may assume the OpenTofu role through OIDC."
  type        = string
  default     = "OWASP/Nest"
}

variable "project_name" {
  description = "The name of the project."
  type        = string
  default     = "nest"
}

variable "shared_data_bucket_name" {
  description = "Global S3 bucket for shared public data (e.g. nest.dump)"
  type        = string
  default     = "owasp-nest-shared-data"
}
