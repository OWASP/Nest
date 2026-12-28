mock_provider "aws" {}

variables {
  common_tags                   = { Environment = "test", Project = "nest" }
  django_allowed_hosts          = "nest.owasp.dev"
  django_allowed_origins        = "https://nest.owasp.dev"
  django_aws_static_bucket_name = "nest-test-static-abcd1234"
  django_configuration          = "Staging"
  django_db_host                = "db.example.com"
  django_db_name                = "nest_db"
  django_db_port                = "5432"
  django_db_user                = "nest_user"
  django_redis_host             = "redis.example.com"
  django_release_version        = "1.0.0"
  django_settings_module        = "settings.staging"
  environment                   = "test"
  next_server_csrf_url          = "https://nest.owasp.dev/csrf"
  next_server_graphql_url       = "https://nest.owasp.dev/graphql"
  nextauth_url                  = "https://nest.owasp.dev"
  project_name                  = "nest"
}

run "test_django_algolia_application_id_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_algolia_application_id.name == "/${var.project_name}/${var.environment}/DJANGO_ALGOLIA_APPLICATION_ID"
    error_message = "DJANGO_ALGOLIA_APPLICATION_ID must follow path: /{project}/{environment}/DJANGO_ALGOLIA_APPLICATION_ID."
  }
}

run "test_django_algolia_application_id_is_secure_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_algolia_application_id.type == "SecureString"
    error_message = "DJANGO_ALGOLIA_APPLICATION_ID must be stored as SecureString."
  }
}

run "test_django_allowed_hosts_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_allowed_hosts.name == "/${var.project_name}/${var.environment}/DJANGO_ALLOWED_HOSTS"
    error_message = "DJANGO_ALLOWED_HOSTS must follow path: /{project}/{environment}/DJANGO_ALLOWED_HOSTS."
  }
}

run "test_django_allowed_hosts_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_allowed_hosts.type == "String"
    error_message = "DJANGO_ALLOWED_HOSTS must be stored as String."
  }
}

run "test_django_allowed_origins_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_allowed_origins.name == "/${var.project_name}/${var.environment}/DJANGO_ALLOWED_ORIGINS"
    error_message = "DJANGO_ALLOWED_ORIGINS must follow path: /{project}/{environment}/DJANGO_ALLOWED_ORIGINS."
  }
}

run "test_django_allowed_origins_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_allowed_origins.type == "String"
    error_message = "DJANGO_ALLOWED_ORIGINS must be stored as String."
  }
}

run "test_django_aws_storage_bucket_name_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_aws_storage_bucket_name.name == "/${var.project_name}/${var.environment}/DJANGO_AWS_STORAGE_BUCKET_NAME"
    error_message = "DJANGO_AWS_STORAGE_BUCKET_NAME must follow path: /{project}/{environment}/DJANGO_AWS_STORAGE_BUCKET_NAME."
  }
}

run "test_django_aws_storage_bucket_name_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_aws_storage_bucket_name.type == "String"
    error_message = "DJANGO_AWS_STORAGE_BUCKET_NAME must be stored as String."
  }
}

run "test_django_configuration_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_configuration.name == "/${var.project_name}/${var.environment}/DJANGO_CONFIGURATION"
    error_message = "DJANGO_CONFIGURATION must follow path: /{project}/{environment}/DJANGO_CONFIGURATION."
  }
}

run "test_django_configuration_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_configuration.type == "String"
    error_message = "DJANGO_CONFIGURATION must be stored as String."
  }
}

run "test_django_db_host_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_host.name == "/${var.project_name}/${var.environment}/DJANGO_DB_HOST"
    error_message = "DJANGO_DB_HOST must follow path: /{project}/{environment}/DJANGO_DB_HOST."
  }
}

run "test_django_db_host_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_host.type == "String"
    error_message = "DJANGO_DB_HOST must be stored as String."
  }
}

run "test_django_db_name_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_name.name == "/${var.project_name}/${var.environment}/DJANGO_DB_NAME"
    error_message = "DJANGO_DB_NAME must follow path: /{project}/{environment}/DJANGO_DB_NAME."
  }
}

run "test_django_db_name_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_name.type == "String"
    error_message = "DJANGO_DB_NAME must be stored as String."
  }
}

run "test_django_db_port_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_port.name == "/${var.project_name}/${var.environment}/DJANGO_DB_PORT"
    error_message = "DJANGO_DB_PORT must follow path: /{project}/{environment}/DJANGO_DB_PORT."
  }
}

run "test_django_db_port_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_port.type == "String"
    error_message = "DJANGO_DB_PORT must be stored as String."
  }
}

run "test_django_db_user_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_user.name == "/${var.project_name}/${var.environment}/DJANGO_DB_USER"
    error_message = "DJANGO_DB_USER must follow path: /{project}/{environment}/DJANGO_DB_USER."
  }
}

run "test_django_db_user_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_db_user.type == "String"
    error_message = "DJANGO_DB_USER must be stored as String."
  }
}

run "test_django_github_app_id_disabled_by_default" {
  command = plan
  assert {
    condition     = length(aws_ssm_parameter.django_github_app_id) == 0
    error_message = "DJANGO_GITHUB_APP_ID must not be created when enable_additional_parameters is false."
  }
}

run "test_django_github_app_id_is_string" {
  command = plan
  variables {
    enable_additional_parameters = true
  }
  assert {
    condition     = aws_ssm_parameter.django_github_app_id[0].type == "String"
    error_message = "DJANGO_GITHUB_APP_ID must be stored as String."
  }
}

run "test_django_github_app_id_path_format" {
  command = plan
  variables {
    enable_additional_parameters = true
  }
  assert {
    condition     = aws_ssm_parameter.django_github_app_id[0].name == "/${var.project_name}/${var.environment}/DJANGO_GITHUB_APP_ID"
    error_message = "DJANGO_GITHUB_APP_ID must follow path: /{project}/{environment}/DJANGO_GITHUB_APP_ID."
  }
}

run "test_django_github_app_installation_id_disabled_by_default" {
  command = plan
  assert {
    condition     = length(aws_ssm_parameter.django_github_app_installation_id) == 0
    error_message = "DJANGO_GITHUB_APP_INSTALLATION_ID must not be created when enable_additional_parameters is false."
  }
}

run "test_django_github_app_installation_id_is_string" {
  command = plan
  variables {
    enable_additional_parameters = true
  }
  assert {
    condition     = aws_ssm_parameter.django_github_app_installation_id[0].type == "String"
    error_message = "DJANGO_GITHUB_APP_INSTALLATION_ID must be stored as String."
  }
}

run "test_django_github_app_installation_id_path_format" {
  command = plan
  variables {
    enable_additional_parameters = true
  }
  assert {
    condition     = aws_ssm_parameter.django_github_app_installation_id[0].name == "/${var.project_name}/${var.environment}/DJANGO_GITHUB_APP_INSTALLATION_ID"
    error_message = "DJANGO_GITHUB_APP_INSTALLATION_ID must follow path: /{project}/{environment}/DJANGO_GITHUB_APP_INSTALLATION_ID."
  }
}

run "test_django_redis_host_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_redis_host.name == "/${var.project_name}/${var.environment}/DJANGO_REDIS_HOST"
    error_message = "DJANGO_REDIS_HOST must follow path: /{project}/{environment}/DJANGO_REDIS_HOST."
  }
}

run "test_django_redis_host_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_redis_host.type == "String"
    error_message = "DJANGO_REDIS_HOST must be stored as String."
  }
}

run "test_django_redis_use_tls_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_redis_use_tls.name == "/${var.project_name}/${var.environment}/DJANGO_REDIS_USE_TLS"
    error_message = "DJANGO_REDIS_USE_TLS must follow path: /{project}/{environment}/DJANGO_REDIS_USE_TLS."
  }
}

run "test_django_redis_use_tls_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_redis_use_tls.type == "String"
    error_message = "DJANGO_REDIS_USE_TLS must be stored as String."
  }
}

run "test_django_release_version_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_release_version.type == "String"
    error_message = "DJANGO_RELEASE_VERSION must be stored as String."
  }
}

run "test_django_release_version_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_release_version.name == "/${var.project_name}/${var.environment}/DJANGO_RELEASE_VERSION"
    error_message = "DJANGO_RELEASE_VERSION must follow path: /{project}/{environment}/DJANGO_RELEASE_VERSION."
  }
}

run "test_django_settings_module_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_settings_module.name == "/${var.project_name}/${var.environment}/DJANGO_SETTINGS_MODULE"
    error_message = "DJANGO_SETTINGS_MODULE must follow path: /{project}/{environment}/DJANGO_SETTINGS_MODULE."
  }
}

run "test_django_settings_module_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.django_settings_module.type == "String"
    error_message = "DJANGO_SETTINGS_MODULE must be stored as String."
  }
}

run "test_next_server_csrf_url_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_csrf_url.name == "/${var.project_name}/${var.environment}/NEXT_SERVER_CSRF_URL"
    error_message = "NEXT_SERVER_CSRF_URL must follow path: /{project}/{environment}/NEXT_SERVER_CSRF_URL."
  }
}

run "test_next_server_csrf_url_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_csrf_url.type == "String"
    error_message = "NEXT_SERVER_CSRF_URL must be stored as String."
  }
}

run "test_next_server_disable_ssr_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_disable_ssr.name == "/${var.project_name}/${var.environment}/NEXT_SERVER_DISABLE_SSR"
    error_message = "NEXT_SERVER_DISABLE_SSR must follow path: /{project}/{environment}/NEXT_SERVER_DISABLE_SSR."
  }
}

run "test_next_server_disable_ssr_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_disable_ssr.type == "String"
    error_message = "NEXT_SERVER_DISABLE_SSR must be stored as String."
  }
}

run "test_next_server_github_client_id_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_github_client_id.name == "/${var.project_name}/${var.environment}/NEXT_SERVER_GITHUB_CLIENT_ID"
    error_message = "NEXT_SERVER_GITHUB_CLIENT_ID must follow path: /{project}/{environment}/NEXT_SERVER_GITHUB_CLIENT_ID."
  }
}

run "test_next_server_github_client_id_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_github_client_id.type == "String"
    error_message = "NEXT_SERVER_GITHUB_CLIENT_ID must be stored as String."
  }
}

run "test_next_server_graphql_url_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_graphql_url.name == "/${var.project_name}/${var.environment}/NEXT_SERVER_GRAPHQL_URL"
    error_message = "NEXT_SERVER_GRAPHQL_URL must follow path: /{project}/{environment}/NEXT_SERVER_GRAPHQL_URL."
  }
}

run "test_next_server_graphql_url_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.next_server_graphql_url.type == "String"
    error_message = "NEXT_SERVER_GRAPHQL_URL must be stored as String."
  }
}

run "test_nextauth_url_path_format" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.nextauth_url.name == "/${var.project_name}/${var.environment}/NEXTAUTH_URL"
    error_message = "NEXTAUTH_URL must follow path: /{project}/{environment}/NEXTAUTH_URL."
  }
}

run "test_nextauth_url_is_string" {
  command = plan
  assert {
    condition     = aws_ssm_parameter.nextauth_url.type == "String"
    error_message = "NEXTAUTH_URL must be stored as String."
  }
}

run "test_nestbot_parameters_disabled_by_default" {
  command = plan

  assert {
    condition     = length(aws_ssm_parameter.nestbot_django_settings_module) == 0
    error_message = "NestBot parameters must not exist unless NestBot is enabled."
  }

  assert {
    condition     = length(output.nestbot_ssm_parameter_arns) == 0
    error_message = "No NestBot parameter overrides must be exported when NestBot is disabled."
  }
}

run "test_nestbot_django_settings_module" {
  command = plan

  variables {
    enable_nestbot = true
  }

  assert {
    condition     = aws_ssm_parameter.nestbot_django_settings_module[0].name == "/${var.project_name}/${var.environment}/NESTBOT_DJANGO_SETTINGS_MODULE"
    error_message = "NestBot settings module must follow path: /{project}/{environment}/NESTBOT_DJANGO_SETTINGS_MODULE."
  }

  assert {
    condition     = aws_ssm_parameter.nestbot_django_settings_module[0].type == "String" && aws_ssm_parameter.nestbot_django_settings_module[0].value == "settings.nestbot"
    error_message = "NestBot settings module must be a String parameter defaulting to settings.nestbot."
  }
}

run "test_nestbot_configuration_defaults" {
  command = plan

  variables {
    enable_nestbot = true
  }

  assert {
    condition     = aws_ssm_parameter.nestbot_llm_provider[0].value == "openai" && aws_ssm_parameter.nestbot_embedding_provider[0].value == "openai"
    error_message = "NestBot must start on OpenAI for answers and embeddings until reconfigured."
  }

  assert {
    condition     = aws_ssm_parameter.nestbot_bedrock_model_name[0].value == "to-be-set-in-aws-console" && aws_ssm_parameter.nestbot_aws_default_region[0].value == var.aws_region
    error_message = "The Bedrock model must start as a placeholder and the region must be the environment's."
  }

  assert {
    condition     = toset(keys(output.nestbot_ssm_parameter_arns)) == toset(["AWS_DEFAULT_REGION", "BEDROCK_MODEL_NAME", "DJANGO_SETTINGS_MODULE", "EMBEDDING_PROVIDER", "LLM_PROVIDER"])
    error_message = "NestBot must receive its settings module, provider selection and Bedrock configuration."
  }

  assert {
    condition = alltrue([
      for name in ["AWS_DEFAULT_REGION", "BEDROCK_MODEL_NAME", "DJANGO_SETTINGS_MODULE", "EMBEDDING_PROVIDER", "LLM_PROVIDER"] :
      contains([
        aws_ssm_parameter.nestbot_aws_default_region[0].name,
        aws_ssm_parameter.nestbot_bedrock_model_name[0].name,
        aws_ssm_parameter.nestbot_django_settings_module[0].name,
        aws_ssm_parameter.nestbot_embedding_provider[0].name,
        aws_ssm_parameter.nestbot_llm_provider[0].name,
      ], "/${var.project_name}/${var.environment}/NESTBOT_${name}")
    ])
    error_message = "NestBot parameters must follow path: /{project}/{environment}/NESTBOT_{NAME}."
  }
}
