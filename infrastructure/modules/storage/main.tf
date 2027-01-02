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

resource "random_id" "suffix" {
  byte_length = 4
}

module "fixtures_bucket" {
  source = "./modules/s3-bucket"

  bucket_name     = "${var.fixtures_bucket_name}-${random_id.suffix.hex}"
  kms_key_arn     = var.kms_key_arn
  prevent_destroy = var.prevent_destroy
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-fixtures"
  })
}

resource "aws_iam_policy" "fixtures_read_only" {
  name        = "${var.project_name}-${var.environment}-fixtures-read-only"
  description = "Allows read-only access to the fixtures S3 bucket"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject"]
      Resource = ["arn:aws:s3:::${var.fixtures_bucket_name}-${random_id.suffix.hex}/*"]
    }]
  })
  tags = var.common_tags
}

module "shared_data_bucket" {
  count  = var.create_shared_data_bucket ? 1 : 0
  source = "./modules/shared-data-bucket"

  common_tags = merge(var.common_tags, {
    Purpose = "owasp-nest-shared-data"
  })
  prevent_destroy = var.prevent_destroy
}

module "static_bucket" {
  source = "./modules/s3-bucket"

  allow_public_read = true
  bucket_name       = "${var.project_name}-${var.environment}-static-${random_id.suffix.hex}"
  prevent_destroy   = var.prevent_destroy
  tags = merge(var.common_tags, {
    Name = "${var.project_name}-${var.environment}-static"
  })
}

resource "aws_iam_policy" "static_read_write" {
  name        = "${var.project_name}-${var.environment}-static-read-write"
  description = "Allows read/write access to the static files S3 bucket"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject",
        "s3:ListBucket"
      ]
      Resource = [
        module.static_bucket.arn,
        "${module.static_bucket.arn}/*"
      ]
    }]
  })
  tags = var.common_tags
}
