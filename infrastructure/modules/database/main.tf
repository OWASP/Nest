terraform {
  required_version = "~> 1.13.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.9.0"
    }
  }
}

locals {
  db_password          = local.generate_db_password ? random_password.db_password.result : var.db_password
  generate_db_password = var.db_password == null || var.db_password == ""
}

resource "aws_db_subnet_group" "main" {
  name       = "${var.project_name}-${var.environment}-db-subnet-group"
  subnet_ids = var.db_subnet_ids
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-db-subnet-group"
  })
}

resource "random_password" "db_password" {
  length = 32
  # Avoid special characters that might cause issues.
  override_special = "!#$%&*()-_=+[]{}<>:?"
  special          = true

  lifecycle {
    enabled = nonsensitive(local.generate_db_password)
  }
}

resource "aws_db_instance" "main" {
  allocated_storage               = var.db_allocated_storage
  backup_retention_period         = var.db_backup_retention_period
  backup_window                   = var.db_backup_window
  copy_tags_to_snapshot           = var.db_copy_tags_to_snapshot
  db_name                         = var.db_name
  db_subnet_group_name            = aws_db_subnet_group.main.name
  deletion_protection             = var.db_deletion_protection
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
  engine                          = "postgres"
  engine_version                  = var.db_engine_version
  final_snapshot_identifier       = var.db_skip_final_snapshot ? null : lower("${var.project_name}-${var.environment}-db-final-snapshot")
  identifier                      = lower("${var.project_name}-${var.environment}-db")
  instance_class                  = var.db_instance_class
  maintenance_window              = var.db_maintenance_window
  password                        = local.db_password
  publicly_accessible             = false
  skip_final_snapshot             = var.db_skip_final_snapshot
  storage_encrypted               = true
  storage_type                    = var.db_storage_type
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-postgres"
  })
  username               = var.db_user
  vpc_security_group_ids = var.security_group_ids
}

resource "aws_secretsmanager_secret" "db_credentials" {
  description             = "Stores the credentials for the RDS database"
  kms_key_id              = var.kms_key_arn
  name                    = "${var.project_name}-${var.environment}-db-credentials"
  recovery_window_in_days = var.secret_recovery_window_in_days
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-db-credentials"
  })
}

resource "aws_secretsmanager_secret_version" "db_credentials" {
  secret_id = aws_secretsmanager_secret.db_credentials.id
  secret_string = jsonencode({
    username = var.db_user
    password = local.db_password
  })
}

resource "aws_secretsmanager_secret" "django_db_password" {
  description             = "Database password used by Django."
  kms_key_id              = var.kms_key_arn
  name                    = "/${var.project_name}/${var.environment}/DJANGO_DB_PASSWORD"
  recovery_window_in_days = var.secret_recovery_window_in_days
  tags                    = var.common_tags
}

resource "aws_secretsmanager_secret_version" "django_db_password" {
  secret_id     = aws_secretsmanager_secret.django_db_password.id
  secret_string = local.db_password
}

resource "aws_iam_role" "rds_proxy" {
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "rds.amazonaws.com"
        }
      }
    ]
  })
  name                 = "${var.project_name}-${var.environment}-rds-proxy-role"
  permissions_boundary = var.permissions_boundary_arn
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-rds-proxy-role"
  })

  lifecycle {
    enabled = var.enable_rds_proxy
  }
}

resource "aws_iam_role_policy" "rds_proxy" {
  name = "${var.project_name}-${var.environment}-rds-proxy-policy"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action   = ["kms:Decrypt"]
        Effect   = "Allow"
        Resource = var.kms_key_arn
      },
      {
        Action   = ["secretsmanager:GetSecretValue"]
        Effect   = "Allow"
        Resource = aws_secretsmanager_secret.db_credentials.arn
      }
    ]
  })
  role = aws_iam_role.rds_proxy.id

  lifecycle {
    enabled = var.enable_rds_proxy
  }
}

resource "aws_db_proxy" "main" {
  auth {
    auth_scheme = "SECRETS"
    description = "Database credentials"
    iam_auth    = "DISABLED"
    secret_arn  = aws_secretsmanager_secret.db_credentials.arn
  }

  debug_logging       = false
  engine_family       = "POSTGRESQL"
  idle_client_timeout = 1800
  name                = "${var.project_name}-${var.environment}-proxy"
  require_tls         = true
  role_arn            = aws_iam_role.rds_proxy.arn

  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-rds-proxy"
  })
  vpc_security_group_ids = var.proxy_security_group_ids
  vpc_subnet_ids         = var.db_subnet_ids

  lifecycle {
    enabled = var.enable_rds_proxy

    precondition {
      condition     = length(var.proxy_security_group_ids) > 0
      error_message = "proxy_security_group_ids must be provided when enable_rds_proxy is true."
    }
  }
}

resource "aws_db_proxy_default_target_group" "main" {
  connection_pool_config {
    connection_borrow_timeout    = 120
    max_connections_percent      = 100
    max_idle_connections_percent = 50
  }

  db_proxy_name = aws_db_proxy.main.name

  lifecycle {
    enabled = var.enable_rds_proxy
  }
}

resource "aws_db_proxy_target" "main" {
  db_instance_identifier = aws_db_instance.main.identifier
  db_proxy_name          = aws_db_proxy.main.name
  target_group_name      = aws_db_proxy_default_target_group.main.name

  lifecycle {
    enabled = var.enable_rds_proxy
  }
}
