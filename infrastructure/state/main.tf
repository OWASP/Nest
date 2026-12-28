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
  common_tags = {
    Environment = "state"
    ManagedBy   = "Terraform"
    Project     = var.project_name
  }
  bucket_suffix      = var.append_random_resource_name_suffix ? "-${random_id.suffix.hex}" : ""
  state_environments = toset(var.state_environments)
  # Environments whose bootstrap job runs in GitHub Actions; each gets a bootstrap role and its own bootstrap state bucket.
  # "meta" is the bucket for this stack's own state.
  # "localstack" is local-only and does not use GitHub OIDC or bootstrap resources.
  bootstrap_role_environments = setsubtract(local.state_environments, ["localstack", "meta"])
  bootstrap_state_buckets     = { for env in local.bootstrap_role_environments : "bootstrap-${env}" => env }
  github_oidc_host            = "token.actions.githubusercontent.com"
  # Bucket key => environment whose KMS key encrypts the bucket by default.
  state_bucket_kms_environments = merge({ for env in local.state_environments : env => env }, local.bootstrap_state_buckets)
  state_buckets                 = toset(keys(local.state_bucket_kms_environments))
}

# Account-wide identity provider that lets GitHub Actions assume IAM roles without access keys.
resource "aws_iam_openid_connect_provider" "github" {
  count = length(local.bootstrap_role_environments) > 0 ? 1 : 0

  client_id_list = ["sts.amazonaws.com"]
  tags = merge(local.common_tags, {
    Name = "github-actions"
  })
  url = "https://token.actions.githubusercontent.com"
}

# Roles the CI/CD bootstrap job assumes through GitHub OIDC to manage each environment's OpenTofu role.
resource "aws_iam_role" "bootstrap" {
  for_each = local.bootstrap_role_environments

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = ["sts:AssumeRoleWithWebIdentity"]
        Condition = {
          StringEquals = {
            "${local.github_oidc_host}:aud" = "sts.amazonaws.com"
            "${local.github_oidc_host}:sub" = "repo:${var.github_repository}:environment:${each.key}"
          }
        }
        Effect = "Allow"
        Principal = {
          Federated = aws_iam_openid_connect_provider.github[0].arn
        }
      },
    ]
  })
  name = "${var.project_name}-${each.key}-bootstrap"
  tags = merge(local.common_tags, {
    Environment = each.key
    Name        = "${var.project_name}-${each.key}-bootstrap"
  })
}

resource "aws_iam_role_policy" "bootstrap" {
  for_each = local.bootstrap_role_environments

  name   = "${var.project_name}-${each.key}-bootstrap"
  policy = data.aws_iam_policy_document.bootstrap[each.key].json
  role   = aws_iam_role.bootstrap[each.key].id
}

module "kms" {
  source = "../modules/kms"

  alias_name   = "alias/${var.project_name}-${each.key}-state"
  for_each     = local.state_environments
  common_tags  = merge(local.common_tags, { Environment = each.key })
  environment  = "${each.key}-state"
  project_name = var.project_name
}

resource "random_id" "suffix" {
  byte_length = 4
}

data "aws_caller_identity" "current" {}

data "aws_iam_policy_document" "bootstrap" {
  for_each = local.bootstrap_role_environments

  statement {
    sid       = "S3StateList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state["bootstrap-${each.key}"].arn]
  }

  statement {
    sid    = "S3StateAccess"
    effect = "Allow"
    actions = [
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:PutObject",
    ]
    resources = ["${aws_s3_bucket.state["bootstrap-${each.key}"].arn}/*"]
  }

  statement {
    sid    = "IAMManagement"
    effect = "Allow"
    actions = [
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
    ]
    resources = [
      "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/${var.project_name}-${each.key}-*-terraform",
      "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${var.project_name}-${each.key}-terraform",
    ]
  }

  statement {
    sid    = "KMSStateAccess"
    effect = "Allow"
    actions = [
      "kms:Decrypt",
      "kms:DescribeKey",
      "kms:Encrypt",
      "kms:GenerateDataKey",
    ]
    resources = [module.kms[each.key].key_arn]
  }
}

data "aws_iam_policy_document" "logs" {
  for_each = local.state_buckets

  statement {
    actions   = ["s3:PutObject"]
    effect    = "Allow"
    resources = ["${aws_s3_bucket.logs[each.key].arn}/*"]
    sid       = "s3-log-delivery"

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = [aws_s3_bucket.state[each.key].arn]
    }
    principals {
      identifiers = ["logging.s3.amazonaws.com"]
      type        = "Service"
    }
  }
}

data "aws_iam_policy_document" "state_https_only" {
  for_each  = local.state_buckets
  policy_id = "ForceHTTPS"

  statement {
    actions = ["s3:*"]
    effect  = "Deny"
    sid     = "HTTPSOnly"

    resources = [
      aws_s3_bucket.state[each.key].arn,
      "${aws_s3_bucket.state[each.key].arn}/*",
    ]

    condition {
      test     = "Bool"
      values   = ["false"]
      variable = "aws:SecureTransport"
    }
    principals {
      identifiers = ["*"]
      type        = "AWS"
    }
  }
}

resource "aws_s3_bucket" "logs" { # NOSONAR
  for_each = local.state_buckets

  bucket = "${var.project_name}-${each.key}-terraform-state-logs${local.bucket_suffix}"
  tags = merge(local.common_tags, {
    Environment = each.key
    Name        = "${var.project_name}-${each.key}-terraform-state-logs"
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "logs" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.logs[each.key].id

  rule {
    id     = "expire-logs"
    status = "Enabled"

    abort_incomplete_multipart_upload {
      days_after_initiation = var.abort_incomplete_multipart_upload_days
    }
    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_version_expiration_days
    }
    expiration {
      days = var.expire_log_days
    }
  }
}

resource "aws_s3_bucket_policy" "logs" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.logs[each.key].id
  policy = data.aws_iam_policy_document.logs[each.key].json
}

resource "aws_s3_bucket_public_access_block" "logs" {
  for_each = local.state_buckets

  block_public_acls       = true
  block_public_policy     = true
  bucket                  = aws_s3_bucket.logs[each.key].id
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.logs[each.key].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "logs" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.logs[each.key].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "state" { # NOSONAR
  for_each = local.state_buckets

  bucket              = "${var.project_name}-${each.key}-terraform-state${local.bucket_suffix}"
  object_lock_enabled = true
  tags = merge(local.common_tags, {
    Environment = each.key
    Name        = "${var.project_name}-${each.key}-terraform-state"
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.state[each.key].id

  rule {
    id     = "delete-old-versions"
    status = "Enabled"

    abort_incomplete_multipart_upload {
      days_after_initiation = var.abort_incomplete_multipart_upload_days
    }
    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_version_expiration_days
    }
  }
}

resource "aws_s3_bucket_logging" "state" {
  for_each = local.state_buckets

  bucket        = aws_s3_bucket.state[each.key].id
  target_bucket = aws_s3_bucket.logs[each.key].id
  target_prefix = "s3/"
}

resource "aws_s3_bucket_object_lock_configuration" "state" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.state[each.key].id

  depends_on = [aws_s3_bucket_versioning.state]

  rule {
    default_retention {
      days = 30
      mode = "GOVERNANCE"
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.state[each.key].id
  policy = data.aws_iam_policy_document.state_https_only[each.key].json
}

resource "aws_s3_bucket_public_access_block" "state" {
  for_each = local.state_buckets

  block_public_acls       = true
  block_public_policy     = true
  bucket                  = aws_s3_bucket.state[each.key].id
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.state[each.key].id

  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = module.kms[local.state_bucket_kms_environments[each.key]].key_arn
      sse_algorithm     = "aws:kms"
    }
  }
}

resource "aws_s3_bucket_versioning" "state" {
  for_each = local.state_buckets

  bucket = aws_s3_bucket.state[each.key].id

  versioning_configuration {
    status = "Enabled"
  }
}
