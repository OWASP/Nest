terraform {
  required_version = "~> 1.16.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.67.0"
    }
  }
}

resource "aws_ecr_repository" "main" {
  image_tag_mutability = "IMMUTABLE"
  name                 = var.name

  tags = merge(var.common_tags, {
    Name = "${var.name}-ecr"
  })

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "main" {
  policy = jsonencode({
    rules = [
      {
        action = {
          type = "expire"
        }
        description  = "Keep only the last 7 images."
        rulePriority = 1
        selection = {
          countNumber = 7
          countType   = "imageCountMoreThan"
          tagStatus   = "any"
        }
      }
    ]
  })
  repository = aws_ecr_repository.main.name
}
