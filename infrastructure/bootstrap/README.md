## Users

`bootstrap` creates a role for each environment that the CI/CD pipeline assumes through GitHub OIDC.
The role trusts only workflow jobs of this repository that run in the matching GitHub environment.
The `var.environment` is used to create an environment specific role.
Only a single role is created per apply, multiple environments require multiple runs.

The role is denied every non-read IAM action on itself, its own policies and the `nest-<environment>-bootstrap` role, so a deploy job cannot widen its own access.

The stack also creates the `nest-<environment>-permissions-boundary-terraform` policy.
The role may only create a role, or change a role's policies, while that role carries the policy as its permissions boundary, so a deploy job cannot create a role more powerful than the application needs.
The boundary mirrors what the roles in `infrastructure/modules` need, scoped to the environment's own resources:

| Roles | May |
| ----- | --- |
| ECS execution roles | log in to ECR, pull from `nest-<environment>-*` repositories, write to `/aws/ecs/nest-<environment>-*` log groups, read the environment's parameters and secrets |
| ECS task roles | read and write the `nest-<environment>-static-*` bucket, read the `nest-<environment>-fixtures-*` bucket |
| EventBridge role | run `nest-<environment>-*` task definitions on the environment's clusters and pass roles to ECS tasks |
| RDS proxy role | read the `nest-<environment>-db-credentials` secret |
| VPC flow logs role | write to the `/aws/vpc-flow-logs/nest-<environment>` log group |

KMS use is limited to decrypting and generating data keys with the `alias/nest-<environment>` key, and the OpenTofu state buckets are denied outright.

> [!NOTE]
> A permission that is missing from the boundary has no effect even when a role's policy grants it.
> When a role in `infrastructure/modules` needs a new permission, or `fixtures_bucket_name` is set to a name outside `nest-<environment>-fixtures`, extend the boundary as well.

In CI/CD the stack is applied by the `nest-<environment>-bootstrap` role created in `infrastructure/state`.
The `nest-bootstrap` IAM user is only needed to apply it locally, e.g. for a new environment.

## Inline Permissions

Use the following inline permissions for the `nest-bootstrap` IAM User:

*Note*: replace the placeholders with appropriate values.

```json
{
 "Version": "2012-10-17",
 "Statement": [
  {
   "Sid": "S3StateAccess",
   "Effect": "Allow",
   "Action": [
    "s3:DeleteObject",
    "s3:GetObject",
    "s3:ListBucket",
    "s3:PutObject"
   ],
   "Resource": [
    "arn:aws:s3:::nest-bootstrap-*-terraform-state-*",
    "arn:aws:s3:::nest-bootstrap-*-terraform-state-*/*"
   ]
  },
  {
   "Sid": "IAMManagement",
   "Effect": "Allow",
   "Action": [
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
    "iam:UpdateRole"
   ],
   "Resource": [
    "arn:aws:iam::AWS_ACCOUNT_ID:role/nest-*-terraform",
    "arn:aws:iam::AWS_ACCOUNT_ID:policy/nest-*-terraform"
   ]
  },
  {
   "Sid": "KMSManagement",
   "Effect": "Allow",
   "Action": [
    "kms:Decrypt",
    "kms:DescribeKey",
    "kms:Encrypt",
    "kms:GenerateDataKey"
   ],
   "Resource": "AWS_BACKEND_KMS_KEY_ARN"
  }
 ]
}
```

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
| ---- | ------- |
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | ~> 1.13.0 |
| <a name="requirement_aws"></a> [aws](#requirement\_aws) | ~> 6.73.0 |

## Providers

| Name | Version |
| ---- | ------- |
| <a name="provider_aws"></a> [aws](#provider\_aws) | 6.73.0 |

## Modules

No modules.

## Resources

| Name | Type |
| ---- | ---- |
| [aws_iam_policy.part_one](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_policy) | resource |
| [aws_iam_policy.part_three](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_policy) | resource |
| [aws_iam_policy.part_two](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_policy) | resource |
| [aws_iam_policy.permissions_boundary](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_policy) | resource |
| [aws_iam_role.terraform](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role) | resource |
| [aws_iam_role_policy.self_protection](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_iam_role_policy_attachment.attach_part_one](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy_attachment) | resource |
| [aws_iam_role_policy_attachment.attach_part_three](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy_attachment) | resource |
| [aws_iam_role_policy_attachment.attach_part_two](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy_attachment) | resource |
| [aws_caller_identity.current](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/caller_identity) | data source |
| [aws_iam_policy_document.part_one](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.part_three](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.part_two](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.permissions_boundary](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.self_protection](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| <a name="input_aws_region"></a> [aws\_region](#input\_aws\_region) | The AWS region to deploy resources in. | `string` | `"us-east-2"` | no |
| <a name="input_environment"></a> [environment](#input\_environment) | The environment to create OpenTofu roles for. | `string` | n/a | yes |
| <a name="input_github_repository"></a> [github\_repository](#input\_github\_repository) | The GitHub repository (owner/name) whose workflows may assume the OpenTofu role through OIDC. | `string` | `"OWASP/Nest"` | no |
| <a name="input_project_name"></a> [project\_name](#input\_project\_name) | The name of the project. | `string` | `"nest"` | no |
| <a name="input_shared_data_bucket_name"></a> [shared\_data\_bucket\_name](#input\_shared\_data\_bucket\_name) | Global S3 bucket for shared public data (e.g. nest.dump) | `string` | `"owasp-nest-shared-data"` | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| <a name="output_permissions_boundary_arn"></a> [permissions\_boundary\_arn](#output\_permissions\_boundary\_arn) | The ARN of the permissions boundary every role created by the OpenTofu role must carry. |
| <a name="output_terraform_role_arn"></a> [terraform\_role\_arn](#output\_terraform\_role\_arn) | The ARN of the OpenTofu IAM role. |
<!-- END_TF_DOCS -->
