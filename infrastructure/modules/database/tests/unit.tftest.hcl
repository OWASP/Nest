mock_provider "aws" {}

variables {
  common_tags          = { Environment = "test", Project = "nest" }
  db_allocated_storage = 20
  db_engine_version    = "16.13"
  db_instance_class    = "db.t3.micro"
  db_name              = "nest_db"
  db_subnet_ids        = ["subnet-12345678"]
  db_user              = "nest_user"
  enable_rds_proxy     = false
  environment          = "test"
  kms_key_arn          = "arn:aws:kms:us-east-2:123456789012:key/12345678-1234-1234-1234-123456789012"
  project_name         = "nest"
  security_group_ids   = ["sg-12345678"]
}

run "test_database_not_publicly_accessible" {
  command = plan

  assert {
    condition     = aws_db_instance.main.publicly_accessible == false
    error_message = "Database must not be publicly accessible."
  }
}

run "test_db_identifier_format" {
  command = plan

  assert {
    condition     = aws_db_instance.main.identifier == lower("${var.project_name}-${var.environment}-db")
    error_message = "Database identifier must follow naming convention: {project}-{environment}-db."
  }
}

run "test_deletion_protection_enabled" {
  command = plan

  assert {
    condition     = aws_db_instance.main.deletion_protection
    error_message = "Deletion protection must be enabled by default."
  }
}

run "test_engine_is_postgres" {
  command = plan

  assert {
    condition     = aws_db_instance.main.engine == "postgres"
    error_message = "Database engine must be postgres."
  }
}

run "test_engine_version" {
  command = plan

  assert {
    condition     = aws_db_instance.main.engine_version == var.db_engine_version
    error_message = "Database engine version must match configured version."
  }
}

run "test_password_generated_when_not_provided" {
  command = plan

  assert {
    condition     = length(random_password.db_password) == 1
    error_message = "Database password must be generated when not provided."
  }
}

run "test_password_not_generated_when_provided" {
  command = plan

  variables {
    db_password = "test-password-123"
  }

  assert {
    condition     = length(random_password.db_password) == 0
    error_message = "Database password must not be generated when provided."
  }

  assert {
    condition     = aws_secretsmanager_secret_version.django_db_password.secret_string == var.db_password
    error_message = "The Django database secret must store the supplied password."
  }
}

run "test_proxy_created_when_enabled" {
  command = plan

  variables {
    enable_rds_proxy         = true
    proxy_security_group_ids = ["sg-proxy12345"]
  }

  assert {
    condition     = length(aws_db_proxy.main) == 1
    error_message = "RDS proxy must be created when enable_rds_proxy is true."
  }
}

run "test_proxy_engine_family" {
  command = plan

  variables {
    enable_rds_proxy         = true
    proxy_security_group_ids = ["sg-proxy12345"]
  }

  assert {
    condition     = aws_db_proxy.main[0].engine_family == "POSTGRESQL"
    error_message = "RDS proxy engine family must be POSTGRESQL."
  }
}

run "test_proxy_not_created_when_disabled" {
  command = plan

  assert {
    condition     = length(aws_db_proxy.main) == 0
    error_message = "RDS proxy must not be created when enable_rds_proxy is false."
  }
}

run "test_proxy_requires_tls" {
  command = plan

  variables {
    enable_rds_proxy         = true
    proxy_security_group_ids = ["sg-proxy12345"]
  }

  assert {
    condition     = aws_db_proxy.main[0].require_tls
    error_message = "RDS proxy must require TLS."
  }
}

run "test_ssm_parameter_is_secure_string" {
  command = plan

  assert {
    condition     = aws_ssm_parameter.django_db_password[0].type == "SecureString"
    error_message = "Database password must be stored as SecureString."
  }
}

run "test_ssm_parameter_path_format" {
  command = plan

  assert {
    condition     = aws_ssm_parameter.django_db_password[0].name == "/${var.project_name}/${var.environment}/DJANGO_DB_PASSWORD"
    error_message = "SSM parameter must follow path: /{project}/{environment}/DJANGO_DB_PASSWORD."
  }
}

run "test_database_secret_preserves_password" {
  command = apply

  variables {
    secret_recovery_window_in_days = 30
  }

  assert {
    condition     = aws_secretsmanager_secret.django_db_password.name == aws_ssm_parameter.django_db_password[0].name
    error_message = "The Django database secret must use the existing SSM parameter name."
  }

  assert {
    condition     = aws_secretsmanager_secret.django_db_password.kms_key_id == var.kms_key_arn
    error_message = "The Django database secret must use the configured KMS key."
  }

  assert {
    condition     = aws_secretsmanager_secret.django_db_password.recovery_window_in_days == var.secret_recovery_window_in_days
    error_message = "The Django database secret must use the configured recovery window."
  }

  assert {
    condition     = aws_secretsmanager_secret_version.django_db_password.secret_string == aws_db_instance.main.password
    error_message = "The Django database secret must store the generated RDS password."
  }

  assert {
    condition     = aws_secretsmanager_secret_version.django_db_password.secret_string == aws_ssm_parameter.django_db_password[0].value
    error_message = "The Django database secret must match the existing SSM parameter value."
  }
}

run "test_storage_encrypted" {
  command = plan

  assert {
    condition     = aws_db_instance.main.storage_encrypted
    error_message = "Database storage must be encrypted."
  }
}

run "test_subnet_group_uses_provided_subnets" {
  command = plan

  assert {
    condition     = toset(aws_db_subnet_group.main.subnet_ids) == toset(var.db_subnet_ids)
    error_message = "Subnet group must use the provided subnet IDs."
  }
}

run "test_retained_password_matches_secret" {
  command = apply

  assert {
    condition     = aws_ssm_parameter.django_db_password[0].value == local.db_password
    error_message = "The retained legacy parameter must keep the working credential."
  }
}

run "test_cleanup_preserves_generated_password" {
  command = apply

  variables {
    retain_legacy_credential_parameters = false
  }

  assert {
    condition     = length(aws_ssm_parameter.django_db_password) == 0
    error_message = "Only explicit cleanup may remove the legacy password parameter."
  }

  assert {
    condition     = jsondecode(aws_secretsmanager_secret_version.db_credentials.secret_string).password == local.db_password
    error_message = "Cleanup must preserve the password used by the service and Secrets Manager."
  }
}
