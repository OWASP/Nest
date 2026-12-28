variable "abort_incomplete_multipart_upload_days" {
  description = "The number of days after which an incomplete multipart upload is aborted."
  type        = number
  default     = 7
}

variable "append_random_resource_name_suffix" {
  description = "Whether to append a random hex suffix to resource names."
  type        = bool
  default     = true
}

variable "aws_region" {
  description = "The AWS region to deploy resources in."
  type        = string
  default     = "us-east-2"
}

variable "expire_log_days" {
  description = "The number of days to expire logs after."
  type        = number
  default     = 90
}

variable "github_repository" {
  description = "The GitHub repository (owner/name) whose workflows may assume the bootstrap roles through OIDC."
  type        = string
  default     = "OWASP/Nest"
}

variable "noncurrent_version_expiration_days" {
  description = "The number of days an object is noncurrent before it is expired."
  type        = number
  default     = 30
}

variable "project_name" {
  description = "The name of the project."
  type        = string
  default     = "nest"
}

variable "s3_use_path_style" {
  description = "Use path-style S3 addressing."
  type        = bool
  default     = false
}

variable "state_environments" {
  description = "A list of environments to create separate state buckets for; `meta` holds this stack's own state."
  type        = list(string)
  default     = ["meta", "production", "staging"]

  validation {
    condition = alltrue([
      for env in var.state_environments : contains(["localstack", "meta", "production", "staging"], env)
    ])
    error_message = "Each environment must be 'localstack', 'meta', 'production' or 'staging'."
  }
}
