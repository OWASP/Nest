terraform {
  required_version = "~> 1.13.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }
}

locals {
  signature_bundle_key = "signatures/${var.public_read_object_key}.sigstore.json"
}

resource "aws_s3_bucket" "nest_shared_data" {
  bucket = var.bucket_name

  lifecycle {
    prevent_destroy = true
  }

  tags = merge(var.common_tags, {
    Name = var.bucket_name
  })
}

resource "aws_s3_bucket_public_access_block" "nest_shared_data" {
  bucket = aws_s3_bucket.nest_shared_data.id

  block_public_acls       = true
  block_public_policy     = false
  ignore_public_acls      = true
  restrict_public_buckets = false
}

resource "aws_s3_bucket_policy" "nest_shared_data" {
  bucket     = aws_s3_bucket.nest_shared_data.id
  depends_on = [aws_s3_bucket_public_access_block.nest_shared_data]

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action    = ["s3:GetObject", "s3:GetObjectVersion"]
        Effect    = "Allow"
        Principal = "*"
        Resource  = ["${aws_s3_bucket.nest_shared_data.arn}/${var.public_read_object_key}"]
        Sid       = "AllowPublicReadNestDump"
      },
      {
        # Anonymous clients need the public Cosign bundle referenced by the dump metadata.
        Action    = ["s3:GetObject", "s3:GetObjectVersion"]
        Effect    = "Allow"
        Principal = "*" # NOSONAR: Only versions of the public signature bundle.
        Resource  = ["${aws_s3_bucket.nest_shared_data.arn}/${local.signature_bundle_key}"]
        Sid       = "AllowPublicReadNestDumpSignatureVersion"
      },
      {
        Action = "s3:*"
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
        Effect = "Deny"
        Principal = {
          AWS = "*"
        }
        Resource = [
          aws_s3_bucket.nest_shared_data.arn,
          "${aws_s3_bucket.nest_shared_data.arn}/*"
        ]
        Sid = "HTTPSOnly"
      }
    ]
  })
}

resource "aws_s3_bucket_server_side_encryption_configuration" "nest_shared_data" {
  bucket = aws_s3_bucket.nest_shared_data.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "nest_shared_data" {
  bucket = aws_s3_bucket.nest_shared_data.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "nest_shared_data" {
  bucket = aws_s3_bucket.nest_shared_data.id

  rule {
    id     = "abort-incomplete-multipart-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = var.abort_incomplete_multipart_upload_days
    }
  }

  rule {
    id     = "delete-old-fixture-versions"
    status = "Enabled"

    # Current archives can reference noncurrent bundles, so retain bundle versions.
    filter {
      prefix = var.public_read_object_key
    }

    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_version_expiration_days
    }
  }

  lifecycle {
    precondition {
      condition     = !startswith(local.signature_bundle_key, var.public_read_object_key)
      error_message = "The archive expiration prefix must exclude the signature bundle key."
    }
  }
}
