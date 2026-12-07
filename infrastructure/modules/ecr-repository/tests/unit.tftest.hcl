mock_provider "aws" {}

variables {
  common_tags = {
    Environment = "test"
    Project     = "nest"
  }
  name = "nest-test-nestbot"
}

run "test_repository_name" {
  command = plan

  assert {
    condition     = aws_ecr_repository.main.name == var.name
    error_message = "ECR repository name must match the configured name."
  }
}

run "test_repository_tag_mutability" {
  command = plan

  assert {
    condition     = aws_ecr_repository.main.image_tag_mutability == "IMMUTABLE"
    error_message = "ECR repository must have immutable image tags."
  }
}

run "test_ecr_repository_scan_on_push_enabled" {
  command = plan

  assert {
    condition     = aws_ecr_repository.main.image_scanning_configuration[0].scan_on_push == true
    error_message = "ECR repository must have scan on push enabled."
  }
}

run "test_lifecycle_policy_retains_seven_images" {
  command = plan

  assert {
    condition     = jsondecode(aws_ecr_lifecycle_policy.main.policy).rules[0].selection.countNumber == 7
    error_message = "ECR lifecycle policy must retain the last 7 images."
  }
}
