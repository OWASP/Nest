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
    arn        = "arn:aws:iam::160885282306:user/nest-state"
    user_id    = "EXAMPLE"
  }
}

override_data {
  target = module.kms["meta"].data.aws_caller_identity.current
  values = {
    account_id = "160885282306"
    arn        = "arn:aws:iam::160885282306:user/nest-state"
    user_id    = "EXAMPLE"
  }
}

override_data {
  target = module.kms["production"].data.aws_caller_identity.current
  values = {
    account_id = "160885282306"
    arn        = "arn:aws:iam::160885282306:user/nest-state"
    user_id    = "EXAMPLE"
  }
}

override_data {
  target = module.kms["staging"].data.aws_caller_identity.current
  values = {
    account_id = "160885282306"
    arn        = "arn:aws:iam::160885282306:user/nest-state"
    user_id    = "EXAMPLE"
  }
}

override_resource {
  target = module.kms["meta"].aws_kms_key.main
  values = {
    arn = "arn:aws:kms:us-east-2:160885282306:key/00000000-0000-0000-0000-000000000001"
  }
}

override_resource {
  target = module.kms["production"].aws_kms_key.main
  values = {
    arn = "arn:aws:kms:us-east-2:160885282306:key/00000000-0000-0000-0000-000000000002"
  }
}

override_resource {
  target = module.kms["staging"].aws_kms_key.main
  values = {
    arn = "arn:aws:kms:us-east-2:160885282306:key/00000000-0000-0000-0000-000000000003"
  }
}

override_resource {
  target = aws_iam_openid_connect_provider.github
  values = {
    arn = "arn:aws:iam::160885282306:oidc-provider/token.actions.githubusercontent.com"
  }
}

override_resource {
  target = aws_iam_role.bootstrap["production"]
  values = {
    id = "nest-production-bootstrap"
  }
}

override_resource {
  target = aws_iam_role.bootstrap["staging"]
  values = {
    id = "nest-staging-bootstrap"
  }
}

override_resource {
  target = random_id.suffix
  values = {
    hex = "abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.state["meta"]
  values = {
    arn = "arn:aws:s3:::nest-meta-terraform-state-abcd1234"
    id  = "nest-meta-terraform-state-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.state["production"]
  values = {
    arn = "arn:aws:s3:::nest-production-terraform-state-abcd1234"
    id  = "nest-production-terraform-state-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.state["staging"]
  values = {
    arn = "arn:aws:s3:::nest-staging-terraform-state-abcd1234"
    id  = "nest-staging-terraform-state-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.state["bootstrap-production"]
  values = {
    arn = "arn:aws:s3:::nest-bootstrap-production-terraform-state-abcd1234"
    id  = "nest-bootstrap-production-terraform-state-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.state["bootstrap-staging"]
  values = {
    arn = "arn:aws:s3:::nest-bootstrap-staging-terraform-state-abcd1234"
    id  = "nest-bootstrap-staging-terraform-state-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.logs["meta"]
  values = {
    arn = "arn:aws:s3:::nest-meta-terraform-state-logs-abcd1234"
    id  = "nest-meta-terraform-state-logs-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.logs["production"]
  values = {
    arn = "arn:aws:s3:::nest-production-terraform-state-logs-abcd1234"
    id  = "nest-production-terraform-state-logs-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.logs["staging"]
  values = {
    arn = "arn:aws:s3:::nest-staging-terraform-state-logs-abcd1234"
    id  = "nest-staging-terraform-state-logs-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.logs["bootstrap-production"]
  values = {
    arn = "arn:aws:s3:::nest-bootstrap-production-terraform-state-logs-abcd1234"
    id  = "nest-bootstrap-production-terraform-state-logs-abcd1234"
  }
}

override_resource {
  target = aws_s3_bucket.logs["bootstrap-staging"]
  values = {
    arn = "arn:aws:s3:::nest-bootstrap-staging-terraform-state-logs-abcd1234"
    id  = "nest-bootstrap-staging-terraform-state-logs-abcd1234"
  }
}

run "test_github_oidc_and_bootstrap_roles" {
  command = plan

  assert {
    condition = alltrue([
      aws_iam_openid_connect_provider.github.url == "https://token.actions.githubusercontent.com",
      aws_iam_openid_connect_provider.github.client_id_list == toset(["sts.amazonaws.com"]),
      toset(keys(aws_iam_role.bootstrap)) == toset(["production", "staging"]),
    ])
    error_message = "GitHub OIDC provider and bootstrap roles must be configured for production and staging only."
  }

  assert {
    condition = alltrue([
      for env, role in aws_iam_role.bootstrap :
      alltrue([
        role.name == "${var.project_name}-${env}-bootstrap",
        length(jsondecode(role.assume_role_policy).Statement) == 1,
        jsondecode(role.assume_role_policy).Statement[0].Effect == "Allow",
        jsondecode(role.assume_role_policy).Statement[0].Action == ["sts:AssumeRoleWithWebIdentity"],
        jsondecode(role.assume_role_policy).Statement[0].Principal == {
          Federated = "arn:aws:iam::160885282306:oidc-provider/token.actions.githubusercontent.com"
        },
        jsondecode(role.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com",
        jsondecode(role.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:${var.github_repository}:environment:${env}",
      ])
    ])
    error_message = "Each bootstrap role must follow the '<project_name>-<env>-bootstrap' naming and trust only GitHub OIDC scoped to the matching repository environment and STS audience."
  }
}

run "test_bootstrap_iam_management_policy" {
  command = plan

  assert {
    condition = alltrue([
      toset(keys(aws_iam_role_policy.bootstrap)) == toset(["production", "staging"]),
      alltrue([
        for env, policy in aws_iam_role_policy.bootstrap :
        alltrue([
          policy.name == "${var.project_name}-${env}-bootstrap",
          policy.role == aws_iam_role.bootstrap[env].id,
        ])
      ]),
    ])
    error_message = "Bootstrap inline policies must exist for production and staging, match '<project_name>-<env>-bootstrap', and attach to the matching bootstrap role."
  }

  assert {
    condition = alltrue([
      for env, doc in data.aws_iam_policy_document.bootstrap :
      alltrue([
        length(doc.statement) == 4,
        alltrue([for statement in doc.statement : statement.effect == "Allow"]),
        toset([for statement in doc.statement : statement.sid]) == toset([
          "S3StateList",
          "S3StateAccess",
          "IAMManagement",
          "KMSStateAccess",
        ]),
        one([
          for statement in doc.statement :
          statement if statement.sid == "IAMManagement"
        ]).effect == "Allow",
        toset(one([
          for statement in doc.statement :
          statement.actions if statement.sid == "IAMManagement"
          ])) == toset([
          "iam:AttachRolePolicy",
          "iam:CreatePolicy",
          "iam:CreatePolicyVersion",
          "iam:CreateRole",
          "iam:DeletePolicy",
          "iam:DeletePolicyVersion",
          "iam:DeleteRole",
          "iam:DeleteRolePolicy",
          "iam:DetachRolePolicy",
          "iam:GetPolicy",
          "iam:GetPolicyVersion",
          "iam:GetRole",
          "iam:GetRolePolicy",
          "iam:ListAttachedRolePolicies",
          "iam:ListInstanceProfilesForRole",
          "iam:ListPolicyVersions",
          "iam:ListRolePolicies",
          "iam:PutRolePolicy",
          "iam:TagPolicy",
          "iam:TagRole",
          "iam:UntagPolicy",
          "iam:UntagRole",
          "iam:UpdateAssumeRolePolicy",
          "iam:UpdateRole",
        ]),
        toset(one([
          for statement in doc.statement :
          statement.resources if statement.sid == "IAMManagement"
          ])) == toset([
          "arn:aws:iam::160885282306:policy/${var.project_name}-${env}-*-terraform",
          "arn:aws:iam::160885282306:role/${var.project_name}-${env}-terraform",
        ]),
        toset(one([
          for statement in doc.statement :
          statement.actions if statement.sid == "S3StateList"
        ])) == toset(["s3:ListBucket"]),
        one([
          for statement in doc.statement :
          statement.resources if statement.sid == "S3StateList"
        ]) == toset(["arn:aws:s3:::${var.project_name}-bootstrap-${env}-terraform-state-abcd1234"]),
        toset(one([
          for statement in doc.statement :
          statement.actions if statement.sid == "S3StateAccess"
          ])) == toset([
          "s3:DeleteObject",
          "s3:GetObject",
          "s3:PutObject",
        ]),
        one([
          for statement in doc.statement :
          statement.resources if statement.sid == "S3StateAccess"
        ]) == toset(["arn:aws:s3:::${var.project_name}-bootstrap-${env}-terraform-state-abcd1234/*"]),
        toset(one([
          for statement in doc.statement :
          statement.actions if statement.sid == "KMSStateAccess"
          ])) == toset([
          "kms:Decrypt",
          "kms:DescribeKey",
          "kms:Encrypt",
          "kms:GenerateDataKey",
        ]),
        one([
          for statement in doc.statement :
          statement.resources if statement.sid == "KMSStateAccess"
        ]) == toset([module.kms[env].key_arn]),
      ])
    ])
    error_message = "Bootstrap IAM policies must contain only the four expected statements with exact actions and environment-scoped resources."
  }
}

run "test_state_and_log_bucket_protections" {
  command = plan

  assert {
    condition = alltrue([
      toset(keys(aws_s3_bucket.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_public_access_block.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_public_access_block.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_server_side_encryption_configuration.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_server_side_encryption_configuration.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_versioning.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_versioning.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_object_lock_configuration.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(data.aws_iam_policy_document.state_https_only)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(data.aws_iam_policy_document.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_policy.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_policy.logs)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
      toset(keys(aws_s3_bucket_logging.state)) == toset(["meta", "production", "staging", "bootstrap-production", "bootstrap-staging"]),
    ])
    error_message = "State and log buckets and all protection resources must be created for meta, production, staging, bootstrap-production, and bootstrap-staging."
  }

  assert {
    condition = alltrue([
      for key, bucket in aws_s3_bucket.state :
      alltrue([
        bucket.bucket == "${var.project_name}-${key}-terraform-state-abcd1234",
        bucket.object_lock_enabled == true,
      ])
    ])
    error_message = "State buckets must follow the naming convention and have object lock enabled."
  }

  assert {
    condition = alltrue([
      for key, block in aws_s3_bucket_public_access_block.state :
      alltrue([
        block.bucket == aws_s3_bucket.state[key].id,
        block.block_public_acls == true,
        block.block_public_policy == true,
        block.ignore_public_acls == true,
        block.restrict_public_buckets == true,
      ])
    ])
    error_message = "All public access block settings must be enabled on state buckets."
  }

  assert {
    condition = alltrue([
      for key, block in aws_s3_bucket_public_access_block.logs :
      alltrue([
        block.bucket == aws_s3_bucket.logs[key].id,
        block.block_public_acls == true,
        block.block_public_policy == true,
        block.ignore_public_acls == true,
        block.restrict_public_buckets == true,
      ])
    ])
    error_message = "All public access block settings must be enabled on log buckets."
  }

  assert {
    condition = alltrue([
      for key, sse in aws_s3_bucket_server_side_encryption_configuration.state :
      alltrue([
        sse.bucket == aws_s3_bucket.state[key].id,
        one(sse.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "aws:kms",
        one(sse.rule).apply_server_side_encryption_by_default[0].kms_master_key_id == module.kms[{
          "meta"                 = "meta"
          "production"           = "production"
          "staging"              = "staging"
          "bootstrap-production" = "production"
          "bootstrap-staging"    = "staging"
        }[key]].key_arn,
      ])
    ])
    error_message = "State buckets must use aws:kms encryption with the matching environment KMS key."
  }

  assert {
    condition = alltrue([
      for key, sse in aws_s3_bucket_server_side_encryption_configuration.logs :
      alltrue([
        sse.bucket == aws_s3_bucket.logs[key].id,
        one(sse.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256",
      ])
    ])
    error_message = "Log buckets must use AES256 server-side encryption."
  }

  assert {
    condition = alltrue([
      for key, versioning in aws_s3_bucket_versioning.state :
      alltrue([
        versioning.bucket == aws_s3_bucket.state[key].id,
        versioning.versioning_configuration[0].status == "Enabled",
      ])
    ])
    error_message = "Versioning must be enabled on state buckets."
  }

  assert {
    condition = alltrue([
      for key, versioning in aws_s3_bucket_versioning.logs :
      alltrue([
        versioning.bucket == aws_s3_bucket.logs[key].id,
        versioning.versioning_configuration[0].status == "Enabled",
      ])
    ])
    error_message = "Versioning must be enabled on log buckets."
  }

  assert {
    condition = alltrue([
      for key, lock in aws_s3_bucket_object_lock_configuration.state :
      alltrue([
        lock.bucket == aws_s3_bucket.state[key].id,
        lock.rule[0].default_retention[0].mode == "GOVERNANCE",
        lock.rule[0].default_retention[0].days == 30,
      ])
    ])
    error_message = "State buckets must enforce 30-day GOVERNANCE object lock retention."
  }

  assert {
    condition = alltrue([
      for key, doc in data.aws_iam_policy_document.state_https_only :
      alltrue([
        one(doc.statement).sid == "HTTPSOnly",
        one(doc.statement).effect == "Deny",
        toset(one(doc.statement).actions) == toset(["s3:*"]),
        toset(one(doc.statement).resources) == toset([
          aws_s3_bucket.state[key].arn,
          "${aws_s3_bucket.state[key].arn}/*",
        ]),
        one(one(doc.statement).principals).type == "AWS",
        toset(one(one(doc.statement).principals).identifiers) == toset(["*"]),
        one(one(doc.statement).condition).test == "Bool",
        one(one(doc.statement).condition).variable == "aws:SecureTransport",
        toset(one(one(doc.statement).condition).values) == toset(["false"]),
      ])
    ])
    error_message = "State bucket policies must deny non-HTTPS requests."
  }

  assert {
    condition = alltrue([
      for key, doc in data.aws_iam_policy_document.logs :
      alltrue([
        one(doc.statement).sid == "s3-log-delivery",
        one(doc.statement).effect == "Allow",
        toset(one(doc.statement).actions) == toset(["s3:PutObject"]),
        toset(one(doc.statement).resources) == toset(["${aws_s3_bucket.logs[key].arn}/*"]),
        one(one(doc.statement).principals).type == "Service",
        toset(one(one(doc.statement).principals).identifiers) == toset(["logging.s3.amazonaws.com"]),
        contains([
          for cond in one(doc.statement).condition : {
            test     = cond.test
            variable = cond.variable
            values   = toset(cond.values)
          }
          ], {
          test     = "StringEquals"
          variable = "aws:SourceAccount"
          values   = toset(["160885282306"])
        }),
        contains([
          for cond in one(doc.statement).condition : {
            test     = cond.test
            variable = cond.variable
            values   = toset(cond.values)
          }
          ], {
          test     = "ArnLike"
          variable = "aws:SourceArn"
          values   = toset([aws_s3_bucket.state[key].arn])
        }),
      ])
    ])
    error_message = "Log bucket policies must allow S3 log delivery scoped to the log bucket, current account, and source state bucket."
  }

  assert {
    condition = alltrue([
      for key, policy in aws_s3_bucket_policy.state :
      policy.bucket == aws_s3_bucket.state[key].id
    ])
    error_message = "Each state bucket must have a bucket policy attached to its own bucket ID."
  }

  assert {
    condition = alltrue([
      for key, policy in aws_s3_bucket_policy.logs :
      policy.bucket == aws_s3_bucket.logs[key].id
    ])
    error_message = "Each log bucket must have a bucket policy attached to its own bucket ID."
  }

  assert {
    condition = alltrue([
      for key, logging in aws_s3_bucket_logging.state :
      alltrue([
        logging.bucket == aws_s3_bucket.state[key].id,
        logging.target_bucket == aws_s3_bucket.logs[key].id,
        logging.target_prefix == "s3/",
      ])
    ])
    error_message = "State buckets must log access to their corresponding log bucket under s3/."
  }
}

run "test_invalid_state_environment_rejected" {
  command = plan

  variables {
    state_environments = ["dev"]
  }

  expect_failures = [
    var.state_environments,
  ]
}
