provider "aws" {
  access_key                  = "mock"
  region                      = "us-east-2"
  secret_key                  = "mock"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
}

override_data {
  target = data.aws_caller_identity.current
  values = {
    account_id = "160885282306"
    arn        = "arn:aws:iam::160885282306:user/nest-bootstrap"
    user_id    = "EXAMPLE"
  }
}

variables {
  environment  = "staging"
  project_name = "nest"
}

run "test_resource_names" {
  command = plan

  assert {
    condition = alltrue([
      aws_iam_role.terraform.name == "${var.project_name}-${var.environment}-terraform",
      aws_iam_policy.part_one.name == "${var.project_name}-${var.environment}-part-one-terraform",
      aws_iam_policy.part_two.name == "${var.project_name}-${var.environment}-part-two-terraform",
      aws_iam_policy.part_three.name == "${var.project_name}-${var.environment}-part-three-terraform",
      aws_iam_policy.permissions_boundary.name == "${var.project_name}-${var.environment}-permissions-boundary-terraform",
    ])
    error_message = "Bootstrap resource names must follow the '<project_name>-<environment>-<resource>' format."
  }

  assert {
    condition = alltrue([
      length(jsondecode(aws_iam_role.terraform.assume_role_policy).Statement) == 1,
      jsondecode(aws_iam_role.terraform.assume_role_policy).Statement[0].Action == ["sts:AssumeRoleWithWebIdentity"],
      jsondecode(aws_iam_role.terraform.assume_role_policy).Statement[0].Principal == { Federated = "arn:aws:iam::160885282306:oidc-provider/token.actions.githubusercontent.com" },
      jsondecode(aws_iam_role.terraform.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com",
      jsondecode(aws_iam_role.terraform.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:OWASP/Nest:environment:${var.environment}",
    ])
    error_message = "The role must trust only GitHub OIDC, limited to this repository's matching GitHub environment and the STS audience."
  }
}

run "test_role_cannot_change_its_own_identity" {
  command = plan

  assert {
    condition = alltrue([
      length(jsondecode(aws_iam_role_policy.self_protection.policy).Statement) == 1,
      jsondecode(aws_iam_role_policy.self_protection.policy).Statement[0].Effect == "Deny",
      toset(jsondecode(aws_iam_role_policy.self_protection.policy).Statement[0].NotAction) == toset(["iam:Get*", "iam:List*"]),
      toset(jsondecode(aws_iam_role_policy.self_protection.policy).Statement[0].Resource) == toset([
        "arn:aws:iam::160885282306:policy/${var.project_name}-${var.environment}-*-terraform",
        "arn:aws:iam::160885282306:role/${var.project_name}-${var.environment}-bootstrap",
        "arn:aws:iam::160885282306:role/${var.project_name}-${var.environment}-terraform",
      ]),
    ])
    error_message = "The OpenTofu role must be denied every non-read IAM action on itself, its policies and the bootstrap role."
  }
}

run "test_role_changes_require_permissions_boundary" {
  command = plan

  assert {
    condition = alltrue([
      for statement in jsondecode(data.aws_iam_policy_document.part_three.json).Statement :
      statement.Condition == { StringEquals = { "iam:PermissionsBoundary" = "arn:aws:iam::160885282306:policy/${var.project_name}-${var.environment}-permissions-boundary-terraform" } }
      if statement.Sid == "IAMBoundedRoleManagement"
    ])
    error_message = "Role creation and permission changes must require the environment's permissions boundary."
  }

  assert {
    condition = toset(one([
      for statement in jsondecode(data.aws_iam_policy_document.part_three.json).Statement :
      statement.Action if statement.Sid == "IAMBoundedRoleManagement"
      ])) == toset([
      "iam:AttachRolePolicy",
      "iam:CreateRole",
      "iam:DeleteRolePolicy",
      "iam:DetachRolePolicy",
      "iam:PutRolePermissionsBoundary",
      "iam:PutRolePolicy",
    ])
    error_message = "IAMBoundedRoleManagement must hold exactly the actions that create a role or change its permissions."
  }

  assert {
    condition = alltrue([
      for action in ["AttachRolePolicy", "CreateRole", "DeleteRolePermissionsBoundary", "DeleteRolePolicy", "DetachRolePolicy", "PutRolePermissionsBoundary", "PutRolePolicy"] :
      !contains(one([
        for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement :
        statement.Action if statement.Sid == "IAMManagement"
      ]), "iam:${action}")
    ])
    error_message = "IAMManagement must not allow creating a role or changing its permissions without the boundary."
  }
}

run "test_permissions_boundary_content" {
  command = plan

  assert {
    condition = alltrue([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      alltrue([for action in flatten([statement.Action]) : !startswith(action, "iam:") && !startswith(action, "sts:") && action != "*"])
      if statement.Effect == "Allow" && statement.Sid != "IAMPassRoleToECSTasks"
    ])
    error_message = "The permissions boundary must not allow IAM or STS actions other than passing roles to ECS tasks."
  }

  assert {
    condition = one([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      statement if statement.Sid == "IAMPassRoleToECSTasks"
    ]).Condition == { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } }
    error_message = "The permissions boundary must limit iam:PassRole to ECS tasks."
  }

  assert {
    condition = [
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      statement.Sid if statement.Effect == "Allow" && contains(flatten([statement.Resource]), "*")
    ] == ["ECRAuth"]
    error_message = "Only the ECR registry login may be allowed on every resource in the permissions boundary."
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      alltrue([for resource in flatten([statement.Resource]) : strcontains(resource, "${var.project_name}-${var.environment}") || strcontains(resource, "/${var.project_name}/${var.environment}/") || strcontains(resource, ":key/*")])
      if statement.Effect == "Allow" && !contains(["BedrockInvokeModel", "ECRAuth"], statement.Sid)
    ])
    error_message = "Every allowed resource in the permissions boundary must be scoped to the environment, except the registry login and AWS-owned Bedrock models."
  }

  assert {
    condition = one([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      statement if statement.Sid == "KMSKeyUsage"
    ]).Condition == { "ForAnyValue:StringEquals" = { "kms:ResourceAliases" = "alias/${var.project_name}-${var.environment}" } }
    error_message = "The permissions boundary must limit KMS usage to the environment's application key."
  }

  assert {
    condition = one([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      statement if statement.Sid == "S3DenyStateBuckets"
    ]).Effect == "Deny"
    error_message = "The permissions boundary must deny access to the OpenTofu state buckets."
  }

  assert {
    condition     = length(data.aws_iam_policy_document.permissions_boundary.minified_json) <= local.iam_policy_size_limit
    error_message = "The permissions boundary is ${length(data.aws_iam_policy_document.permissions_boundary.minified_json)} characters, exceeding the IAM managed policy size limit of ${local.iam_policy_size_limit} characters."
  }
}

run "test_part_one_policy_size" {
  command = plan

  assert {
    condition     = length(data.aws_iam_policy_document.part_one.minified_json) <= local.iam_policy_size_limit
    error_message = "part_one policy is ${length(data.aws_iam_policy_document.part_one.minified_json)} characters, exceeding the IAM managed policy size limit of ${local.iam_policy_size_limit} characters."
  }
}

run "test_part_two_policy_size" {
  command = plan

  assert {
    condition     = length(data.aws_iam_policy_document.part_two.minified_json) <= local.iam_policy_size_limit
    error_message = "part_two policy is ${length(data.aws_iam_policy_document.part_two.minified_json)} characters, exceeding the IAM managed policy size limit of ${local.iam_policy_size_limit} characters."
  }
}

run "test_part_three_policy_size" {
  command = plan

  assert {
    condition     = length(data.aws_iam_policy_document.part_three.minified_json) <= local.iam_policy_size_limit
    error_message = "part_three policy is ${length(data.aws_iam_policy_document.part_three.minified_json)} characters, exceeding the IAM managed policy size limit of ${local.iam_policy_size_limit} characters."
  }
}

run "test_minified_json_is_smaller_than_pretty_json" {
  command = plan

  assert {
    condition = alltrue([
      length(data.aws_iam_policy_document.part_one.minified_json) < length(data.aws_iam_policy_document.part_one.json),
      length(data.aws_iam_policy_document.part_two.minified_json) < length(data.aws_iam_policy_document.part_two.json),
      length(data.aws_iam_policy_document.part_three.minified_json) < length(data.aws_iam_policy_document.part_three.json),
    ])
    error_message = "IAM policies must use minified_json because pretty JSON exceeds the AWS size limit."
  }
}

run "test_pretty_json_exceeds_limit_for_part_one" {
  command = plan

  assert {
    condition     = length(data.aws_iam_policy_document.part_one.json) > local.iam_policy_size_limit
    error_message = "Expected part_one pretty JSON to exceed the IAM size limit for the configured environment, proving minified_json is required."
  }
}

run "test_ecs_service_tagging_permissions" {
  command = plan

  assert {
    condition = alltrue([
      for action in ["ecs:TagResource", "ecs:UntagResource"] :
      contains(one([
        for statement in jsondecode(data.aws_iam_policy_document.part_one.json).Statement :
        statement.Action if statement.Sid == "ECSServiceManagement"
      ]), action)
    ])
    error_message = "ECSServiceManagement must allow tagging ECS services, which CreateService requires when tags are set."
  }
}

run "test_autoscaling_permissions_in_part_two" {
  command = plan

  assert {
    condition = alltrue([
      strcontains(data.aws_iam_policy_document.part_two.json, "application-autoscaling:PutScalingPolicy"),
      strcontains(data.aws_iam_policy_document.part_two.json, "cloudwatch:PutMetricAlarm"),
      strcontains(data.aws_iam_policy_document.part_two.json, "iam:CreateServiceLinkedRole"),
      strcontains(data.aws_iam_policy_document.part_two.json, "TargetTracking-service/${var.project_name}-${var.environment}-"),
    ])
    error_message = "part_two must include environment-scoped ECS auto-scaling permissions."
  }
}

run "test_autoscaling_permissions_not_in_part_one" {
  command = plan

  assert {
    condition = alltrue([
      strcontains(data.aws_iam_policy_document.part_one.json, "application-autoscaling:DescribeScalingActivities"),
      !strcontains(data.aws_iam_policy_document.part_one.json, "application-autoscaling:PutScalingPolicy"),
      !strcontains(data.aws_iam_policy_document.part_one.json, "cloudwatch:PutMetricAlarm"),
    ])
    error_message = "part_one must include DescribeScalingActivities discovery and exclude ECS auto-scaling management permissions."
  }
}

run "test_shared_bucket_permissions_non_production" {
  command = plan

  assert {
    condition = alltrue([
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3Management"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}"),
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3Management"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}/*"),
      !contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3WriteManagement"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}"),
      !contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3WriteManagement"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}/*"),
      !contains([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement.Sid], "S3SharedBucketRestricted"),
    ])
    error_message = "Non-production environments must have read access to the shared data bucket but no write access."
  }
}

run "test_shared_bucket_permissions_production" {
  command = plan

  variables {
    environment = "production"
  }

  assert {
    condition = alltrue([
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3Management"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}"),
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3Management"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}/*"),
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3WriteManagement"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}"),
      contains(one([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement if statement.Sid == "S3WriteManagement"]).Resource, "arn:aws:s3:::${var.shared_data_bucket_name}/*"),
      !contains([for statement in jsondecode(data.aws_iam_policy_document.part_two.json).Statement : statement.Sid], "S3SharedBucketRestricted"),
    ])
    error_message = "The environment with management privileges must have full read and write access to the shared data bucket via S3Management and S3WriteManagement."
  }
}

run "test_permissions_boundary_allows_bedrock_inference_only" {
  command = plan

  assert {
    condition = toset(one([
      for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
      statement if statement.Sid == "BedrockInvokeModel"
    ]).Action) == toset(["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"])
    error_message = "The permissions boundary must allow Bedrock model invocation and nothing else from Bedrock."
  }

  assert {
    condition = alltrue([
      for resource in one([
        for statement in jsondecode(data.aws_iam_policy_document.permissions_boundary.json).Statement :
        statement if statement.Sid == "BedrockInvokeModel"
      ]).Resource : can(regex("^arn:aws:bedrock:\\*:(:foundation-model|[0-9]{12}:inference-profile)/\\*$", resource))
    ])
    error_message = "Bedrock access in the permissions boundary must be limited to foundation models and this account's inference profiles."
  }
}
