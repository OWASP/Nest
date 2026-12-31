mock_provider "aws" {
  mock_resource "aws_ecs_cluster" {
    defaults = {
      arn = "arn:aws:ecs:us-east-2:123456789012:cluster/nest-test-observability-cluster"
    }
  }

  mock_resource "aws_ecs_task_definition" {
    defaults = {
      arn = "arn:aws:ecs:us-east-2:123456789012:task-definition/nest-test-observability-grafana:1"
    }
  }

  mock_resource "aws_iam_policy" {
    defaults = {
      arn = "arn:aws:iam::123456789012:policy/nest-test-observability-policy"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/nest-test-observability-role"
    }
  }

  mock_resource "aws_service_discovery_service" {
    defaults = {
      arn = "arn:aws:servicediscovery:us-east-2:123456789012:service/srv-0123456789abcdef"
    }
  }
}

variables {
  app_security_group_ids = ["sg-backend"]
  aws_region             = "us-east-2"
  common_tags            = { Environment = "test", Project = "nest" }
  environment            = "test"
  kms_key_arn            = "arn:aws:kms:us-east-2:123456789012:key/12345678-1234-1234-1234-123456789012"
  project_name           = "nest"
  subnet_ids             = ["subnet-1", "subnet-2"]
  image                  = "victoriametrics/victoria-metrics:v1.145.0@sha256:c014fb5a711d38cb24fd0673197592cd1394bb903dbb16aea565620c9c8a3d70"
  vpc_id                 = "vpc-12345"
}

run "grafana_https_public_url" {
  command = plan
  variables {
    dashboard_image       = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_domain_name = "grafana.nest.owasp.dev"
  }
  assert {
    condition = (
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_SERVER_DOMAIN"] == "grafana.nest.owasp.dev" &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_SERVER_ROOT_URL"] == "https://grafana.nest.owasp.dev/" &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_SECURITY_COOKIE_SECURE"] == "true"
    )
    error_message = "Grafana must generate HTTPS links and secure cookies for its configured subdomain."
  }
}

run "grafana_rejects_url_in_hostname" {
  command = plan
  variables {
    dashboard_domain_name = "https://grafana.nest.owasp.dev/grafana"
  }
  expect_failures = [var.dashboard_domain_name]
}

run "grafana_release_repository" {
  command = plan

  assert {
    condition = (
      aws_ecr_repository.grafana.name == "nest-test-grafana" &&
      aws_ecr_repository.grafana.image_tag_mutability == "IMMUTABLE" &&
      aws_ecr_repository.grafana.image_scanning_configuration[0].scan_on_push
    )
    error_message = "Grafana releases must use the environment-scoped repository, immutable tags, and push scanning."
  }

  assert {
    condition = (
      aws_ecr_lifecycle_policy.grafana.repository == aws_ecr_repository.grafana.name &&
      jsondecode(aws_ecr_lifecycle_policy.grafana.policy).rules[0].selection.countNumber == 7
    )
    error_message = "Grafana must use the project's seven-image retention policy."
  }
}

run "grafana_runtime_is_opt_in" {
  command = plan
  assert {
    condition = (
      length(aws_ecs_service.grafana) == 0 &&
      length(aws_ecs_task_definition.grafana) == 0 &&
      length(aws_efs_access_point.grafana) == 0 &&
      length(aws_cloudwatch_log_group.grafana) == 0 &&
      length(aws_security_group.grafana) == 0
    )
    error_message = "No Grafana runtime resources should be created without an image."
  }
}

run "grafana_private_single_instance_runtime" {
  command = plan
  variables {
    dashboard_image = "123456789012.dkr.ecr.us-east-2.amazonaws.com/nest-test-grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }

  override_resource {
    target = aws_efs_access_point.grafana[0]
    values = { id = "efs-ap-0123456789abcdef0" }
  }

  override_resource {
    target = aws_security_group.grafana[0]
    values = { id = "sg-0123456789abcdef1" }
  }

  override_resource {
    target = aws_security_group.vm
    values = { id = "sg-0123456789abcdef2" }
  }

  assert {
    condition = (
      aws_ecs_service.grafana[0].desired_count == 0 &&
      aws_ecs_service.grafana[0].health_check_grace_period_seconds == null &&
      aws_ecs_service.grafana[0].network_configuration[0].assign_public_ip == false &&
      toset(aws_ecs_service.grafana[0].network_configuration[0].subnets) == toset(var.subnet_ids) &&
      aws_ecs_service.grafana[0].deployment_maximum_percent == 100 &&
      aws_ecs_service.grafana[0].deployment_minimum_healthy_percent == 0 &&
      one(aws_ecs_service.grafana[0].capacity_provider_strategy).capacity_provider == "FARGATE" &&
      aws_ecs_service.grafana[0].deployment_circuit_breaker[0].rollback
    )
    error_message = "Grafana must default to stopped, omit ALB grace period when unattached, use private on-demand Fargate, and replace tasks without overlapping writers."
  }

  assert {
    condition = (
      aws_ecs_task_definition.grafana[0].runtime_platform[0].cpu_architecture == "ARM64" &&
      jsondecode(aws_ecs_task_definition.grafana[0].container_definitions)[0].user == "472:472" &&
      jsondecode(aws_ecs_task_definition.grafana[0].container_definitions)[0].image == var.dashboard_image &&
      jsondecode(aws_ecs_task_definition.grafana[0].container_definitions)[0].healthCheck.command[1] == "wget --spider -q http://127.0.0.1:3000/api/health || exit 1"
    )
    error_message = "The task must run the supplied ARM64 image as Grafana's non-root user with a health check."
  }

  assert {
    condition = (
      aws_efs_access_point.grafana[0].root_directory[0].path == "/grafana" &&
      aws_efs_access_point.grafana[0].posix_user[0].uid == 472 &&
      aws_efs_access_point.grafana[0].root_directory[0].creation_info[0].permissions == "0700" &&
      one(aws_ecs_task_definition.grafana[0].volume).efs_volume_configuration[0].transit_encryption == "ENABLED" &&
      one(aws_ecs_task_definition.grafana[0].volume).efs_volume_configuration[0].authorization_config[0].access_point_id == aws_efs_access_point.grafana[0].id &&
      jsondecode(aws_ecs_task_definition.grafana[0].container_definitions)[0].mountPoints[0].containerPath == "/var/lib/grafana"
    )
    error_message = "Grafana state must use its own restricted EFS access point over encrypted NFS."
  }

  assert {
    condition = (
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_AUTH_ANONYMOUS_ENABLED"] == "false" &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_USERS_ALLOW_SIGN_UP"] == "false" &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_SECURITY_DISABLE_INITIAL_ADMIN_CREATION"] == "true" &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["O11Y_METRICS_URL"] == "http://victoriametrics.nest-test-observability.internal:8428" &&
      aws_security_group_rule.grafana_to_metrics[0].type == "egress" &&
      aws_security_group_rule.grafana_to_metrics[0].protocol == "tcp" &&
      aws_security_group_rule.grafana_to_metrics[0].from_port == 8428 &&
      aws_security_group_rule.grafana_to_metrics[0].to_port == 8428 &&
      aws_security_group_rule.grafana_to_metrics[0].security_group_id == aws_security_group.grafana[0].id &&
      aws_security_group_rule.grafana_to_metrics[0].source_security_group_id == aws_security_group.vm.id &&
      aws_security_group_rule.metrics_from_grafana[0].type == "ingress" &&
      aws_security_group_rule.metrics_from_grafana[0].protocol == "tcp" &&
      aws_security_group_rule.metrics_from_grafana[0].from_port == 8428 &&
      aws_security_group_rule.metrics_from_grafana[0].to_port == 8428 &&
      aws_security_group_rule.metrics_from_grafana[0].security_group_id == aws_security_group.vm.id &&
      aws_security_group_rule.metrics_from_grafana[0].source_security_group_id == aws_security_group.grafana[0].id
    )
    error_message = "Grafana must query private service discovery over scoped TCP port 8428 without enabling anonymous access, signups, or default admin credentials."
  }
}

run "grafana_bootstraps_with_secrets_manager_password" {
  command = plan
  variables {
    dashboard_image                     = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_desired_count             = 1
    dashboard_admin_password_secret_arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:/nest/test/grafana/admin-password-AbCdEf"
  }
  assert {
    condition = (
      aws_ecs_service.grafana[0].desired_count == 1 &&
      one(local.dashboard_container_definition.secrets).name == "GF_SECURITY_ADMIN_PASSWORD" &&
      one(local.dashboard_container_definition.secrets).valueFrom == var.dashboard_admin_password_secret_arn &&
      !contains([for e in local.dashboard_container_definition.environment : e.name], "GF_SECURITY_ADMIN_PASSWORD") &&
      { for e in local.dashboard_container_definition.environment : e.name => e.value }["GF_SECURITY_DISABLE_INITIAL_ADMIN_CREATION"] == "false"
    )
    error_message = "ECS must inject the bootstrap password by Secrets Manager reference, never as a plaintext environment setting."
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement) == 1 &&
      jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement[0].Resource == var.dashboard_admin_password_secret_arn &&
      jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement[0].Action == ["secretsmanager:GetSecretValue"]
    )
    error_message = "Read permission must cover only the supplied secret; the default Secrets Manager key needs no custom key grant."
  }
}

run "grafana_password_custom_key" {
  command = plan
  variables {
    dashboard_image                      = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_admin_password_secret_arn  = "arn:aws:secretsmanager:us-east-2:123456789012:secret:/nest/test/grafana/admin-password-AbCdEf"
    dashboard_admin_password_kms_key_arn = "arn:aws:kms:us-east-2:123456789012:key/12345678-1234-1234-1234-123456789012"
  }
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement) == 2 &&
      jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement[1].Resource == var.dashboard_admin_password_kms_key_arn &&
      jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement[1].Action == ["kms:Decrypt"] &&
      jsondecode(aws_iam_role_policy.grafana_password[0].policy).Statement[1].Condition.StringEquals["kms:ViaService"] == "secretsmanager.${var.aws_region}.amazonaws.com"
    )
    error_message = "Decryption must be scoped to the supplied customer-managed key via Secrets Manager."
  }
}

run "grafana_rejects_start_without_password" {
  command = plan
  variables {
    dashboard_image         = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_desired_count = 1
  }
  expect_failures = [var.dashboard_desired_count]
}

run "grafana_rejects_plaintext_password" {
  command = plan
  variables {
    dashboard_admin_password_secret_arn = "not-an-arn"
  }
  expect_failures = [var.dashboard_admin_password_secret_arn]
}

run "grafana_role_carries_permissions_boundary" {
  command = plan
  variables {
    permissions_boundary_arn = "arn:aws:iam::123456789012:policy/nest-test-permissions-boundary-terraform"
  }
  assert {
    condition     = aws_iam_role.grafana_execution.permissions_boundary == var.permissions_boundary_arn
    error_message = "The Grafana execution role must carry the configured permissions boundary."
  }
}

run "grafana_rejects_multiple_writers" {
  command = plan
  variables {
    dashboard_image         = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_desired_count = 2
  }
  expect_failures = [var.dashboard_desired_count]
}

run "grafana_rejects_mutable_image" {
  command = plan
  variables {
    dashboard_image = "example.com/grafana:latest"
  }
  expect_failures = [var.dashboard_image]
}

run "grafana_pull_permissions_are_repository_scoped" {
  command = plan

  override_resource {
    target = aws_ecr_repository.grafana
    values = {
      arn            = "arn:aws:ecr:us-east-2:123456789012:repository/nest-test-grafana"
      repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/nest-test-grafana"
    }
  }

  assert {
    condition = (
      length(jsondecode(aws_iam_policy.grafana_image_pull.policy).Statement) == 2 &&
      jsondecode(aws_iam_policy.grafana_image_pull.policy).Statement[0].Action == "ecr:GetAuthorizationToken" &&
      jsondecode(aws_iam_policy.grafana_image_pull.policy).Statement[0].Resource == "*" &&
      toset(jsondecode(aws_iam_policy.grafana_image_pull.policy).Statement[1].Action) == toset([
        "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"
      ]) &&
      jsondecode(aws_iam_policy.grafana_image_pull.policy).Statement[1].Resource == aws_ecr_repository.grafana.arn
    )
    error_message = "Only token authentication may use a wildcard; image access must be pull-only and limited to Grafana's repository."
  }

  override_resource {
    target = aws_iam_policy.grafana_image_pull
    values = {
      arn = "arn:aws:iam::123456789012:policy/nest-test-observability-grafana-image-pull"
    }
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.grafana_execution.assume_role_policy).Statement[0].Principal.Service == "ecs-tasks.amazonaws.com" &&
      aws_iam_role_policy_attachment.grafana_image_pull.role == aws_iam_role.grafana_execution.name &&
      aws_iam_role_policy_attachment.grafana_image_pull.policy_arn == aws_iam_policy.grafana_image_pull.arn
    )
    error_message = "Image pull permissions must belong to the dedicated Grafana ECS execution role."
  }

  assert {
    condition = (
      output.dashboard_ecr_repository_arn == aws_ecr_repository.grafana.arn &&
      output.dashboard_ecr_repository_url == aws_ecr_repository.grafana.repository_url
    )
    error_message = "Repository outputs must identify Grafana's release repository."
  }
}

run "grafana_alb_attachment" {
  command = plan
  variables {
    dashboard_image = "example.com/grafana@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    dashboard_load_balancer = {
      target_group_arn  = "arn:aws:elasticloadbalancing:us-east-2:123456789012:targetgroup/grafana/0123456789abcdef"
      security_group_id = "sg-0123456789abcdef0"
    }
  }
  override_resource {
    target = aws_security_group.grafana[0]
    values = { id = "sg-0123456789abcdef1" }
  }
  assert {
    condition = (
      aws_ecs_service.grafana[0].health_check_grace_period_seconds == 60 &&
      one(aws_ecs_service.grafana[0].load_balancer).target_group_arn == var.dashboard_load_balancer.target_group_arn &&
      one(aws_ecs_service.grafana[0].load_balancer).container_name == local.dashboard_container_definition.name &&
      one(aws_ecs_service.grafana[0].load_balancer).container_port == one(local.dashboard_container_definition.portMappings).containerPort &&
      aws_security_group_rule.grafana_from_alb[0].source_security_group_id == var.dashboard_load_balancer.security_group_id &&
      aws_security_group_rule.alb_to_grafana[0].security_group_id == var.dashboard_load_balancer.security_group_id &&
      aws_security_group_rule.grafana_from_alb[0].security_group_id == aws_security_group.grafana[0].id &&
      aws_security_group_rule.alb_to_grafana[0].source_security_group_id == aws_security_group.grafana[0].id &&
      alltrue([for rule in [aws_security_group_rule.grafana_from_alb[0], aws_security_group_rule.alb_to_grafana[0]] : rule.protocol == "tcp" && rule.from_port == 3000 && rule.to_port == 3000])
    )
    error_message = "The ECS service must set a 60s health-check grace period, register the Grafana container, and allow TCP port 3000 between the ALB and Grafana security groups."
  }
}
