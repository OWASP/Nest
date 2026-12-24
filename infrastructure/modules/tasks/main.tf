terraform {
  required_version = "~> 1.13.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }
}

data "aws_caller_identity" "current" {}

locals {
  create_snapshot_schedule_expression               = var.enable_cron_tasks ? "cron(0 06 ? * MON *)" : null
  crp_recalculate_scores_schedule_expression        = var.enable_cron_tasks ? "cron(30 06 ? * MON *)" : null
  mentorship_sync_modules_data_schedule_expression  = var.enable_cron_tasks ? "cron(30 06 * * ? *)" : null
  slack_sync_data_schedule_expression               = var.enable_cron_tasks ? "cron(0 */6 ? * MON-FRI *)" : null
  sync_data_schedule_expression                     = var.enable_cron_tasks ? "cron(17 05 * * ? *)" : null
  update_project_health_metrics_schedule_expression = var.enable_cron_tasks ? "cron(17 17 * * ? *)" : null
  update_project_health_scores_schedule_expression  = var.enable_cron_tasks ? "cron(22 17 * * ? *)" : null
}

resource "aws_ecs_cluster" "main" {
  name = "${var.project_name}-${var.environment}-tasks-cluster"
  tags = var.common_tags
}

resource "aws_ecs_cluster_capacity_providers" "main" {
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]
  cluster_name       = aws_ecs_cluster.main.name

  default_capacity_provider_strategy {
    base              = 0
    capacity_provider = var.use_fargate_spot ? "FARGATE_SPOT" : "FARGATE"
    weight            = 1
  }
}

resource "aws_iam_role" "ecs_tasks_execution_role" {
  name                 = "${var.project_name}-${var.environment}-ecs-tasks-execution-role"
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.common_tags

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })
}


resource "aws_iam_policy" "ecs_tasks_execution_role_ssm_policy" {
  description = "Allow ECS tasks to read SSM parameters"
  name        = "${var.project_name}-${var.environment}-ecs-tasks-ssm-policy"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([
      {
        Action = [
          "ssm:GetParameters"
        ]
        Effect   = "Allow"
        Resource = "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter/${var.project_name}/${var.environment}/*"
      }
      ], length(var.secret_arns) > 0 ? [
      {
        Action   = ["secretsmanager:GetSecretValue"]
        Effect   = "Allow"
        Resource = var.secret_arns
      }
      ] : [], length(var.secret_arns) > 0 ? [
      {
        Action = ["kms:Decrypt"]
        Condition = {
          StringEquals = {
            "kms:ViaService" = "secretsmanager.${var.aws_region}.amazonaws.com"
          }
        }
        Effect   = "Allow"
        Resource = [var.kms_key_arn]
      }
    ] : [])
  })
  tags = var.common_tags
}

resource "aws_iam_policy" "ecs_tasks_execution_policy" {
  description = "Custom policy for ECS task execution - ECR and CloudWatch Logs access"
  name        = "${var.project_name}-${var.environment}-ecs-tasks-execution-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # NOSEMGREP: terraform.lang.security.iam.no-iam-creds-exposure.no-iam-creds-exposure
        Action = [
          # https://docs.aws.amazon.com/AmazonECR/latest/public/public-repository-policies.html#repository-policy-vs-iam-policy
          "ecr:GetAuthorizationToken"
        ]
        Effect   = "Allow"
        Resource = "*"
      },
      {
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer"
        ]
        Effect   = "Allow"
        Resource = var.ecr_repository_arn
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:log-group:/aws/ecs/${var.project_name}-${var.environment}-*:*"
      }
    ]
  })
  tags = var.common_tags
}

resource "aws_iam_role_policy_attachment" "ecs_tasks_execution_policy_attachment" {
  policy_arn = aws_iam_policy.ecs_tasks_execution_policy.arn
  role       = aws_iam_role.ecs_tasks_execution_role.name
}

resource "aws_iam_role_policy_attachment" "ecs_tasks_execution_role_ssm_policy_attachment" {
  policy_arn = aws_iam_policy.ecs_tasks_execution_role_ssm_policy.arn
  role       = aws_iam_role.ecs_tasks_execution_role.name
}

resource "aws_iam_role" "ecs_task_role" {
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ecs-tasks.amazonaws.com"
        }
      }
    ]
  })
  name                 = "${var.project_name}-${var.environment}-ecs-task-role"
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.common_tags
}

resource "aws_iam_role_policy_attachment" "ecs_task_role_fixtures_s3_access" {
  policy_arn = var.fixtures_read_only_policy_arn
  role       = aws_iam_role.ecs_task_role.name
}

resource "aws_iam_policy" "ecs_task_role_kms" {
  description = "Allow ECS task role to use KMS key for encryption and decryption"
  name        = "${var.project_name}-${var.environment}-ecs-task-kms-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "kms:Decrypt"
        ]
        Effect   = "Allow"
        Resource = var.kms_key_arn
      }
    ]
  })
  tags = var.common_tags
}

resource "aws_iam_role_policy_attachment" "ecs_task_role_kms" {
  policy_arn = aws_iam_policy.ecs_task_role_kms.arn
  role       = aws_iam_role.ecs_task_role.name
}

resource "aws_iam_role" "event_bridge_role" {
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "events.amazonaws.com"
        }
      }
    ]
  })
  name                 = "${var.project_name}-${var.environment}-event-bridge-role"
  permissions_boundary = var.permissions_boundary_arn
  tags                 = var.common_tags
}

resource "aws_iam_policy" "event_bridge_ecs_policy" {
  description = "Allow EventBridge to run ECS tasks"
  name        = "${var.project_name}-${var.environment}-event-bridge-ecs-policy"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "ecs:RunTask"
        Effect = "Allow"
        Condition = {
          ArnLike = {
            "ecs:cluster" = aws_ecs_cluster.main.arn
          }
        }
        Resource = "arn:aws:ecs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:task-definition/${var.project_name}-${var.environment}-*:*"
      },
      {
        # https://docs.aws.amazon.com/AmazonECS/latest/developerguide/CWE_IAM_role.html
        # NOSEMGREP: terraform.lang.security.iam.no-iam-resource-exposure.no-iam-resource-exposure
        Action = "iam:PassRole"
        Effect = "Allow"
        Resource = [
          aws_iam_role.ecs_task_role.arn,
          aws_iam_role.ecs_tasks_execution_role.arn
        ]
      }
    ]
  })
  tags = var.common_tags
}

resource "aws_iam_role_policy_attachment" "event_bridge_policy_attachment" {
  policy_arn = aws_iam_policy.event_bridge_ecs_policy.arn
  role       = aws_iam_role.event_bridge_role.name
}

module "owasp_create_snapshot_task" {
  source = "./modules/task"

  aws_region = var.aws_region
  command = [
    "/bin/sh",
    "-c",
    <<-EOT
    set -e
    EXEC_MODE=direct make owasp-create-snapshot
    EXEC_MODE=direct make owasp-process-snapshots
    EOT
  ]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.create_snapshot_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.create_snapshot_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.create_snapshot_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "owasp-create-snapshot"
  use_fargate_spot             = var.use_fargate_spot
}

module "owasp_crp_recalculate_scores_task" {
  source = "./modules/task"

  aws_region                   = var.aws_region
  command                      = ["/bin/sh", "-c", "EXEC_MODE=direct make owasp-crp-recalculate-scores"]
  common_tags                  = var.common_tags
  container_parameters_arns    = var.container_parameters_arns
  cpu                          = var.crp_recalculate_scores_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.crp_recalculate_scores_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.crp_recalculate_scores_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "owasp-crp-recalculate-scores"
  use_fargate_spot             = var.use_fargate_spot
}

module "sync_data_task" {
  source = "./modules/task"

  aws_region                   = var.aws_region
  command                      = ["/bin/sh", "-c", "EXEC_MODE=direct make sync-data"]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.sync_data_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.sync_data_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.sync_data_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "sync-data"
  use_fargate_spot             = var.use_fargate_spot
}

module "slack_sync_data_task" {
  source = "./modules/task"

  aws_region = var.aws_region
  command = [
    "/bin/sh",
    "-c",
    <<-EOT
    set -e
    EXEC_MODE=direct make slack-sync-data
    EXEC_MODE=direct make slack-check-invite-link
    EXEC_MODE=direct make slack-match-owasp-channels
    EOT
  ]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.slack_sync_data_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.slack_sync_data_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.slack_sync_data_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "slack-sync-data"
  use_fargate_spot             = var.use_fargate_spot
}

module "owasp_update_project_health_metrics_task" {
  source = "./modules/task"

  aws_region = var.aws_region
  command = [
    "/bin/sh",
    "-c",
    <<-EOT
    set -e
    EXEC_MODE=direct make owasp-update-project-health-requirements
    EXEC_MODE=direct make owasp-update-project-health-metrics
    EOT
  ]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.update_project_health_metrics_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.update_project_health_metrics_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.update_project_health_metrics_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "owasp-update-project-health-metrics"
  use_fargate_spot             = var.use_fargate_spot
}

module "owasp_update_project_health_scores_task" {
  source = "./modules/task"

  aws_region                   = var.aws_region
  command                      = ["/bin/sh", "-c", "EXEC_MODE=direct make owasp-update-project-health-scores"]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.update_project_health_scores_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.update_project_health_scores_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.update_project_health_scores_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "owasp-update-project-health-scores"
  use_fargate_spot             = var.use_fargate_spot
}

module "mentorship_sync_modules_data" {
  source = "./modules/task"

  aws_region = var.aws_region
  command = [
    "/bin/sh",
    "-c",
    <<-EOT
    set -e
    EXEC_MODE=direct make mentorship-sync-module-issues
    EXEC_MODE=direct make github-update-pull-requests
    EOT
  ]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.mentorship_sync_modules_data_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  event_bridge_role_arn        = aws_iam_role.event_bridge_role.arn
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.mentorship_sync_modules_data_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  schedule_expression          = local.mentorship_sync_modules_data_schedule_expression
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "mentorship-sync-modules-data"
  use_fargate_spot             = var.use_fargate_spot
}

module "migrate_task" {
  source = "./modules/task"

  aws_region                   = var.aws_region
  command                      = ["/bin/sh", "-c", "EXEC_MODE=direct make migrate"]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.migrate_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.migrate_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "migrate"
  use_fargate_spot             = false
}

module "load_data_task" {
  source = "./modules/task"

  aws_region = var.aws_region
  command = [
    "/bin/sh",
    "-c",
    <<-EOT
    set -e
    echo "Downloading fixture from S3..."
    python -c "
    import boto3
    s3 = boto3.client('s3')
    s3.download_file('${var.fixtures_bucket_name}', 'nest.dump', '/tmp/nest.dump')
    "
    echo "Restoring database..."
    PGPASSWORD=$DJANGO_DB_PASSWORD pg_restore \
      --dbname=$DJANGO_DB_NAME \
      --host=$DJANGO_DB_HOST \
      --port=$DJANGO_DB_PORT \
      --username=$DJANGO_DB_USER \
      --verbose \
      /tmp/nest.dump
    echo "Database restored successfully."
    EOT
  ]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.load_data_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.load_data_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "load-data"
  task_role_arn                = aws_iam_role.ecs_task_role.arn
  use_fargate_spot             = false
}

module "index_data_task" {
  source = "./modules/task"

  aws_region                   = var.aws_region
  command                      = ["/bin/sh", "-c", "EXEC_MODE=direct make index-data"]
  common_tags                  = var.common_tags
  container_secrets_refs       = var.container_secrets_refs
  cpu                          = var.index_data_task_cpu
  ecs_cluster_arn              = aws_ecs_cluster.main.arn
  ecs_tasks_execution_role_arn = aws_iam_role.ecs_tasks_execution_role.arn
  environment                  = var.environment
  image_url                    = "${var.ecr_repository_url}:${var.image_tag}"
  kms_key_arn                  = var.kms_key_arn
  memory                       = var.index_data_task_memory
  private_subnet_ids           = var.private_subnet_ids
  project_name                 = var.project_name
  security_group_ids           = [var.ecs_sg_id]
  task_name                    = "index-data"
  use_fargate_spot             = false
}
