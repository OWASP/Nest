mock_provider "aws" {}

variables {
  bucket_name            = "test-owasp-nest-shared-data"
  common_tags            = { Environment = "test", Project = "nest" }
  public_read_object_key = "nest.dump"
}

run "test_bucket_name" {
  command = plan

  assert {
    condition     = aws_s3_bucket.nest_shared_data.bucket == var.bucket_name
    error_message = "Bucket name must match the bucket_name variable."
  }
}

run "test_public_access_block_allows_anonymous_read_via_policy" {
  command = plan

  assert {
    condition = (
      aws_s3_bucket_public_access_block.nest_shared_data.block_public_acls &&
      !aws_s3_bucket_public_access_block.nest_shared_data.block_public_policy &&
      aws_s3_bucket_public_access_block.nest_shared_data.ignore_public_acls &&
      !aws_s3_bucket_public_access_block.nest_shared_data.restrict_public_buckets
    )
    error_message = "Public access block must allow a bucket policy while blocking ACL-based public access."
  }
}

run "test_versioning_enabled" {
  command = plan

  assert {
    condition     = aws_s3_bucket_versioning.nest_shared_data.versioning_configuration[0].status == "Enabled"
    error_message = "S3 bucket versioning must be enabled."
  }
}

run "test_lifecycle_rule_enabled" {
  command = plan

  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_lifecycle_configuration.nest_shared_data.rule : rule.status == "Enabled"
    ])
    error_message = "S3 lifecycle rules must be enabled."
  }
}

run "test_lifecycle_multipart_abort_days" {
  command = plan

  assert {
    condition = one([
      for rule in aws_s3_bucket_lifecycle_configuration.nest_shared_data.rule :
      rule.abort_incomplete_multipart_upload[0].days_after_initiation
      if length(rule.abort_incomplete_multipart_upload) > 0
    ]) == 7
    error_message = "S3 lifecycle must abort incomplete multipart uploads after 7 days."
  }
}

run "test_lifecycle_noncurrent_expiration_days" {
  command = plan

  assert {
    condition = one([
      for rule in aws_s3_bucket_lifecycle_configuration.nest_shared_data.rule :
      rule.noncurrent_version_expiration[0].noncurrent_days
      if length(rule.noncurrent_version_expiration) > 0
    ]) == 120
    error_message = "S3 lifecycle must expire noncurrent versions after 120 days."
  }
}

run "test_noncurrent_expiration_excludes_signature_bundles" {
  command = plan

  assert {
    condition = [
      for rule in aws_s3_bucket_lifecycle_configuration.nest_shared_data.rule :
      try(rule.filter[0].prefix, null) if length(rule.noncurrent_version_expiration) > 0
    ] == [var.public_read_object_key]
    error_message = "Only the fixture prefix may expire so the current archive's signature version stays readable."
  }
}

run "test_encryption_algorithm" {
  command = plan

  assert {
    condition     = one(aws_s3_bucket_server_side_encryption_configuration.nest_shared_data.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256"
    error_message = "S3 bucket must use SSE-S3 (AES256) encryption."
  }
}

run "test_bucket_policy_includes_public_read_and_https_deny" {
  command = plan

  # Policy JSON embeds the bucket ARN; override ARN so the policy string is known during plan.
  override_resource {
    target          = aws_s3_bucket.nest_shared_data
    override_during = plan
    values = {
      arn = "arn:aws:s3:::test-owasp-nest-shared-data"
      id  = "test-owasp-nest-shared-data"
    }
  }

  assert {
    condition = [
      for statement in jsondecode(aws_s3_bucket_policy.nest_shared_data.policy).Statement :
      statement if statement.Effect == "Allow"
      ] == [
      {
        Action    = ["s3:GetObject"]
        Effect    = "Allow"
        Principal = "*"
        Resource  = ["arn:aws:s3:::test-owasp-nest-shared-data/${var.public_read_object_key}"]
        Sid       = "AllowPublicReadNestDump"
      },
      {
        Action    = ["s3:GetObject", "s3:GetObjectVersion"]
        Effect    = "Allow"
        Principal = "*"
        Resource  = ["arn:aws:s3:::test-owasp-nest-shared-data/signatures/${var.public_read_object_key}.sigstore.json"]
        Sid       = "AllowPublicReadNestDumpSignatureVersion"
      },
    ]
    error_message = "Only the current fixture and current or versioned signature bundles may be read."
  }

  assert {
    condition = one([
      for statement in jsondecode(aws_s3_bucket_policy.nest_shared_data.policy).Statement :
      statement if statement.Sid == "HTTPSOnly"
      ]) == {
      Action    = "s3:*"
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
      Effect    = "Deny"
      Principal = { AWS = "*" }
      Resource  = ["arn:aws:s3:::test-owasp-nest-shared-data", "arn:aws:s3:::test-owasp-nest-shared-data/*"]
      Sid       = "HTTPSOnly"
    }
    error_message = "The bucket and every object must reject insecure transport."
  }
}
