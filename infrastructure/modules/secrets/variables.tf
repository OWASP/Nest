variable "common_tags" {
  description = "A map of common tags to apply to all resources."
  type        = map(string)
  default     = {}
}

variable "enable_additional_secrets" {
  description = "Whether to create additional secrets (e.g. for production)."
  type        = bool
  default     = false
}

variable "environment" {
  description = "The environment (e.g., staging, production)."
  type        = string
}

variable "kms_key_arn" {
  description = "The ARN of the KMS key used to encrypt runtime secrets."
  type        = string
}

variable "project_name" {
  description = "The name of the project."
  type        = string
}

variable "secret_recovery_window_in_days" {
  description = "The number of days that Secrets Manager waits before it can delete the secret. Set to 0 to delete immediately."
  type        = number
  default     = 7

  validation {
    condition     = var.secret_recovery_window_in_days == 0 || (var.secret_recovery_window_in_days >= 7 && var.secret_recovery_window_in_days <= 30)
    error_message = "secret_recovery_window_in_days must be 0 or between 7 and 30."
  }
}

variable "slack_bot_token_suffix" {
  description = "The Suffix for the Slack bot token."
  type        = string
}
