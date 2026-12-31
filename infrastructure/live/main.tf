terraform {
  required_version = "~> 1.13.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
    # tflint-ignore: terraform_unused_required_providers
    random = {
      source  = "hashicorp/random"
      version = "~> 3.9.0"
    }
  }
}

data "aws_caller_identity" "current" {}

locals {
  backend_runtime_secret_arns = toset(concat(
    values(module.secrets.backend_secret_arns),
    [module.cache.redis_password_secret_arn, module.database.db_password_secret_arn],
  ))
  backend_runtime_secrets_refs = merge(
    module.parameters.backend_ssm_parameter_arns,
    module.secrets.backend_secret_arns,
    {
      DJANGO_DB_PASSWORD    = module.database.db_password_secret_arn
      DJANGO_REDIS_PASSWORD = module.cache.redis_password_secret_arn
    }
  )
  common_tags = {
    Environment = var.environment
    ManagedBy   = "Terraform"
    Project     = var.project_name
  }
  fixtures_bucket_name         = coalesce(var.fixtures_bucket_name, "${var.project_name}-${var.environment}-fixtures")
  frontend_runtime_secret_arns = toset(values(module.secrets.frontend_secret_arns))
  frontend_runtime_secrets_refs = merge(
    module.parameters.frontend_ssm_parameter_arns,
    module.secrets.frontend_secret_arns,
  )
  grafana_routing_enabled = var.enable_observability && var.observability_dashboard_image != null && var.observability_dashboard_domain_name != null
  observability_image     = regex("(?m)^FROM (victoriametrics/victoria-metrics:\\S+)", file("${path.root}/../../docker/victoriametrics/Dockerfile"))[0]
  # Created by the bootstrap stack; the OpenTofu role may only manage roles that carry it.
  permissions_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/${var.project_name}-${var.environment}-permissions-boundary-terraform"
}

# The generated credentials moved from the parameters module to the secrets module.
# TODO: remove these blocks once they have been applied to staging and production.
moved {
  from = module.parameters.random_password.django_secret_key
  to   = module.secrets.random_password.django_secret_key
}

moved {
  from = module.parameters.random_password.nextauth_secret
  to   = module.secrets.random_password.nextauth_secret
}

module "alb" {
  source = "../modules/alb"

  alb_sg_id             = module.security.alb_sg_id
  common_tags           = local.common_tags
  domain_name           = var.domain_name
  environment           = var.environment
  frontend_port         = 3000
  grafana_domain_name   = local.grafana_routing_enabled ? var.observability_dashboard_domain_name : null
  project_name          = var.project_name
  public_subnet_ids     = module.networking.public_subnet_ids
  static_s3_bucket_name = module.storage.static_s3_bucket_name
  vpc_id                = module.networking.vpc_id
}

module "backend" {
  source = "../modules/service"

  auto_scaling_cpu_target         = var.auto_scaling_cpu_target
  auto_scaling_scale_in_cooldown  = var.auto_scaling_scale_in_cooldown
  auto_scaling_scale_out_cooldown = var.auto_scaling_scale_out_cooldown
  aws_region                      = var.aws_region
  command                         = ["./entrypoint.sh"]
  common_tags                     = local.common_tags
  container_cpu                   = 1024
  container_memory                = 2048
  container_port                  = 8000
  desired_count                   = var.backend_desired_count
  enable_auto_scaling             = var.backend_enable_auto_scaling
  environment                     = var.environment
  health_check_path               = "/status/"
  image_tag                       = var.backend_image_tag
  kms_key_arn                     = module.kms.key_arn
  max_count                       = var.backend_max_count
  min_count                       = var.backend_min_count
  private_subnet_ids              = module.networking.private_subnet_ids
  permissions_boundary_arn        = local.permissions_boundary_arn
  project_name                    = var.project_name
  secret_arns                     = local.backend_runtime_secret_arns
  secrets_refs                    = local.backend_runtime_secrets_refs
  security_group_id               = module.security.backend_sg_id
  service_name                    = "backend"
  target_group_arn                = module.alb.backend_target_group_arn
  task_role_policy_arns           = [module.storage.static_read_write_policy_arn]
  use_fargate_spot                = var.backend_use_fargate_spot
}

module "cache" {
  source = "../modules/cache"

  common_tags                    = local.common_tags
  environment                    = var.environment
  kms_key_arn                    = module.kms.key_arn
  project_name                   = var.project_name
  redis_engine_version           = var.redis_engine_version
  redis_node_type                = var.redis_node_type
  redis_num_cache_nodes          = var.redis_num_cache_nodes
  redis_port                     = var.redis_port
  secret_recovery_window_in_days = var.secret_recovery_window_in_days
  security_group_ids             = [module.security.redis_sg_id]
  subnet_ids                     = module.networking.private_subnet_ids
}

module "database" {
  source = "../modules/database"

  common_tags                    = local.common_tags
  db_allocated_storage           = var.db_allocated_storage
  db_backup_retention_period     = var.db_backup_retention_period
  db_deletion_protection         = var.db_deletion_protection
  db_engine_version              = var.db_engine_version
  db_instance_class              = var.db_instance_class
  db_name                        = var.db_name
  db_password                    = var.db_password
  db_skip_final_snapshot         = var.db_skip_final_snapshot
  db_storage_type                = var.db_storage_type
  db_subnet_ids                  = module.networking.private_subnet_ids
  db_user                        = var.db_user
  enable_rds_proxy               = var.enable_rds_proxy
  environment                    = var.environment
  kms_key_arn                    = module.kms.key_arn
  permissions_boundary_arn       = local.permissions_boundary_arn
  project_name                   = var.project_name
  proxy_security_group_ids       = [module.security.rds_proxy_sg_id]
  secret_recovery_window_in_days = var.secret_recovery_window_in_days
  security_group_ids             = [module.security.rds_sg_id]
}

module "frontend" {
  source = "../modules/service"

  auto_scaling_cpu_target         = var.auto_scaling_cpu_target
  auto_scaling_scale_in_cooldown  = var.auto_scaling_scale_in_cooldown
  auto_scaling_scale_out_cooldown = var.auto_scaling_scale_out_cooldown
  aws_region                      = var.aws_region
  common_tags                     = local.common_tags
  container_port                  = 3000
  desired_count                   = var.frontend_desired_count
  enable_auto_scaling             = var.frontend_enable_auto_scaling
  environment                     = var.environment
  health_check_path               = "/api/health"
  image_tag                       = var.frontend_image_tag
  kms_key_arn                     = module.kms.key_arn
  max_count                       = var.frontend_max_count
  min_count                       = var.frontend_min_count
  private_subnet_ids              = module.networking.private_subnet_ids
  permissions_boundary_arn        = local.permissions_boundary_arn
  project_name                    = var.project_name
  secret_arns                     = local.frontend_runtime_secret_arns
  secrets_refs                    = local.frontend_runtime_secrets_refs
  security_group_id               = module.security.frontend_sg_id
  service_name                    = "frontend"
  target_group_arn                = module.alb.frontend_target_group_arn
  use_fargate_spot                = var.frontend_use_fargate_spot
}

module "backend_build_cache" {
  source = "../modules/ecr-cache"

  common_tags = local.common_tags
  name        = "${var.project_name}-${var.environment}-backend-cache"
}

module "frontend_build_cache" {
  source = "../modules/ecr-cache"

  common_tags = local.common_tags
  name        = "${var.project_name}-${var.environment}-frontend-cache"
}

module "kms" {
  source = "../modules/kms"

  alias_name   = "alias/${var.project_name}-${var.environment}"
  common_tags  = local.common_tags
  environment  = var.environment
  project_name = var.project_name
}

module "networking" {
  source = "../modules/networking"

  availability_zones                  = var.availability_zones
  aws_region                          = var.aws_region
  common_tags                         = local.common_tags
  enable_vpc_cloudwatch_logs_endpoint = var.enable_vpc_cloudwatch_logs_endpoint
  enable_vpc_ecr_api_endpoint         = var.enable_vpc_ecr_api_endpoint
  enable_vpc_ecr_dkr_endpoint         = var.enable_vpc_ecr_dkr_endpoint
  enable_vpc_s3_endpoint              = var.enable_vpc_s3_endpoint
  enable_vpc_secretsmanager_endpoint  = var.enable_vpc_secretsmanager_endpoint
  enable_vpc_ssm_endpoint             = var.enable_vpc_ssm_endpoint
  environment                         = var.environment
  kms_key_arn                         = module.kms.key_arn
  private_subnet_cidrs                = var.private_subnet_cidrs
  permissions_boundary_arn            = local.permissions_boundary_arn
  project_name                        = var.project_name
  public_subnet_cidrs                 = var.public_subnet_cidrs
  vpc_cidr                            = var.vpc_cidr
}

module "observability" {
  count  = var.enable_observability ? 1 : 0
  source = "../modules/observability"

  app_security_group_ids = [
    module.security.backend_sg_id,
    module.security.frontend_sg_id,
    module.security.tasks_sg_id,
  ]
  assign_public_ip                     = false
  aws_region                           = var.aws_region
  common_tags                          = local.common_tags
  dashboard_admin_password_kms_key_arn = var.observability_dashboard_admin_password_kms_key_arn
  dashboard_admin_password_secret_arn  = var.observability_dashboard_admin_password_secret_arn
  dashboard_desired_count              = var.observability_dashboard_desired_count
  dashboard_domain_name                = var.observability_dashboard_domain_name
  dashboard_image                      = var.observability_dashboard_image
  environment                          = var.environment
  image                                = local.observability_image
  kms_key_arn                          = module.kms.key_arn
  permissions_boundary_arn             = local.permissions_boundary_arn
  project_name                         = var.project_name
  subnet_ids                           = module.networking.private_subnet_ids
  vpc_id                               = module.networking.vpc_id

  dashboard_load_balancer = local.grafana_routing_enabled ? {
    target_group_arn  = module.alb.grafana_target_group_arn
    security_group_id = module.security.alb_sg_id
  } : null
}

module "parameters" {
  source = "../modules/parameters"

  common_tags                   = local.common_tags
  django_configuration          = var.django_configuration
  django_allowed_hosts          = var.domain_name
  django_allowed_origins        = "https://${var.domain_name}"
  django_aws_static_bucket_name = module.storage.static_s3_bucket_name
  django_db_host                = module.database.db_proxy_endpoint
  django_db_name                = var.db_name
  django_db_port                = var.db_port
  django_db_user                = var.db_user
  django_redis_host             = module.cache.redis_primary_endpoint
  django_release_version        = var.django_release_version
  django_settings_module        = var.django_settings_module
  enable_additional_parameters  = var.enable_additional_parameters
  environment                   = var.environment
  next_server_csrf_url          = "https://${var.domain_name}/csrf/"
  next_server_graphql_url       = "https://${var.domain_name}/graphql/"
  nextauth_url                  = "https://${var.domain_name}"
  project_name                  = var.project_name
}

module "secrets" {
  source = "../modules/secrets"

  common_tags                    = local.common_tags
  enable_additional_secrets      = var.enable_additional_parameters
  environment                    = var.environment
  kms_key_arn                    = module.kms.key_arn
  project_name                   = var.project_name
  secret_recovery_window_in_days = var.secret_recovery_window_in_days
  slack_bot_token_suffix         = var.slack_bot_token_suffix
}

module "security" {
  source = "../modules/security"

  common_tags               = local.common_tags
  db_port                   = var.db_port
  enable_rds_proxy          = var.enable_rds_proxy
  enable_vpc_endpoint_rules = var.enable_vpc_ssm_endpoint || var.enable_vpc_cloudwatch_logs_endpoint || var.enable_vpc_ecr_api_endpoint || var.enable_vpc_ecr_dkr_endpoint || var.enable_vpc_secretsmanager_endpoint
  environment               = var.environment
  project_name              = var.project_name
  redis_port                = var.redis_port
  vpc_endpoint_sg_id        = module.networking.vpc_endpoint_security_group_id
  vpc_id                    = module.networking.vpc_id
}

module "storage" {
  source = "../modules/storage"

  common_tags               = local.common_tags
  create_shared_data_bucket = var.create_shared_data_bucket
  environment               = var.environment
  fixtures_bucket_name      = local.fixtures_bucket_name
  kms_key_arn               = module.kms.key_arn
  project_name              = var.project_name
}

module "tasks" {
  source = "../modules/tasks"

  aws_region                    = var.aws_region
  common_tags                   = local.common_tags
  container_secrets_refs        = local.backend_runtime_secrets_refs
  ecr_repository_arn            = module.backend.ecr_repository_arn
  ecr_repository_url            = module.backend.ecr_repository_url
  ecs_sg_id                     = module.security.tasks_sg_id
  enable_cron_tasks             = var.enable_cron_tasks
  environment                   = var.environment
  fixtures_bucket_name          = module.storage.fixtures_s3_bucket_name
  fixtures_read_only_policy_arn = module.storage.fixtures_read_only_policy_arn
  image_tag                     = var.backend_image_tag
  kms_key_arn                   = module.kms.key_arn
  private_subnet_ids            = module.networking.private_subnet_ids
  permissions_boundary_arn      = local.permissions_boundary_arn
  project_name                  = var.project_name
  secret_arns                   = local.backend_runtime_secret_arns
  use_fargate_spot              = var.tasks_use_fargate_spot
}
