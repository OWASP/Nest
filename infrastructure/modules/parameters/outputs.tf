output "backend_ssm_parameter_arns" {
  description = "Map of backend configuration names to SSM parameter ARNs."
  value = merge({
    "DJANGO_ALGOLIA_APPLICATION_ID"  = aws_ssm_parameter.django_algolia_application_id.arn
    "DJANGO_ALLOWED_HOSTS"           = aws_ssm_parameter.django_allowed_hosts.arn
    "DJANGO_ALLOWED_ORIGINS"         = aws_ssm_parameter.django_allowed_origins.arn
    "DJANGO_AWS_STORAGE_BUCKET_NAME" = aws_ssm_parameter.django_aws_storage_bucket_name.arn
    "DJANGO_CONFIGURATION"           = aws_ssm_parameter.django_configuration.arn
    "DJANGO_DB_HOST"                 = aws_ssm_parameter.django_db_host.arn
    "DJANGO_DB_NAME"                 = aws_ssm_parameter.django_db_name.arn
    "DJANGO_DB_PORT"                 = aws_ssm_parameter.django_db_port.arn
    "DJANGO_DB_USER"                 = aws_ssm_parameter.django_db_user.arn
    "DJANGO_REDIS_HOST"              = aws_ssm_parameter.django_redis_host.arn
    "DJANGO_REDIS_USE_TLS"           = aws_ssm_parameter.django_redis_use_tls.arn
    "DJANGO_RELEASE_VERSION"         = aws_ssm_parameter.django_release_version.arn
    "DJANGO_SETTINGS_MODULE"         = aws_ssm_parameter.django_settings_module.arn
    },
    var.enable_additional_parameters ? {
      "DJANGO_GITHUB_APP_ID"              = aws_ssm_parameter.django_github_app_id[0].arn
      "DJANGO_GITHUB_APP_INSTALLATION_ID" = aws_ssm_parameter.django_github_app_installation_id[0].arn
    } : {}
  )
}

output "nestbot_ssm_parameter_arns" {
  description = "Map of configuration names to SSM parameter ARNs that NestBot uses in place of the backend's."
  value = var.enable_nestbot ? {
    "AWS_DEFAULT_REGION"     = aws_ssm_parameter.nestbot_aws_default_region[0].arn
    "BEDROCK_MODEL_NAME"     = aws_ssm_parameter.nestbot_bedrock_model_name[0].arn
    "DJANGO_SETTINGS_MODULE" = aws_ssm_parameter.nestbot_django_settings_module[0].arn
    "EMBEDDING_PROVIDER"     = aws_ssm_parameter.nestbot_embedding_provider[0].arn
    "LLM_PROVIDER"           = aws_ssm_parameter.nestbot_llm_provider[0].arn
  } : {}
}

output "frontend_ssm_parameter_arns" {
  description = "Map of frontend configuration names to SSM parameter ARNs."
  value = {
    "NEXT_SERVER_CSRF_URL"         = aws_ssm_parameter.next_server_csrf_url.arn
    "NEXT_SERVER_DISABLE_SSR"      = aws_ssm_parameter.next_server_disable_ssr.arn
    "NEXT_SERVER_GITHUB_CLIENT_ID" = aws_ssm_parameter.next_server_github_client_id.arn
    "NEXT_SERVER_GRAPHQL_URL"      = aws_ssm_parameter.next_server_graphql_url.arn
    "NEXTAUTH_URL"                 = aws_ssm_parameter.nextauth_url.arn
  }
}
