> [!NOTE]
> Each environment has two state buckets: `nest-<environment>-terraform-state-*` for the main infrastructure and `nest-bootstrap-<environment>-terraform-state-*` for its bootstrap resources, see [infrastructure/bootstrap/README.md](../bootstrap/README.md).
> This stack keeps its own state in the `nest-meta-terraform-state-*` bucket.

Besides the state buckets and their KMS keys, this stack creates what the CI/CD pipeline needs to authenticate without access keys:

- the account's GitHub OIDC provider;
- a `nest-<environment>-bootstrap` role per environment, assumable only by this repository's workflow jobs running in the matching GitHub environment.
  It may only manage that environment's `nest-<environment>-terraform` role and policies and use that environment's bootstrap state bucket.

## Inline Permissions

Use the following inline permissions for the `nest-state` IAM User
*Note*: replace the placeholders with appropriate values.
*Note*: use "*" instead of `AWS_BACKEND_KMS_KEY_ARN` on first `tofu apply`.

```json
{
 "Version": "2012-10-17",
 "Statement": [
  {
   "Sid": "S3Management",
   "Effect": "Allow",
   "Action": [
    "s3:CreateBucket",
    "s3:DeleteBucket",
    "s3:DeleteBucketPolicy",
    "s3:GetAccelerateConfiguration",
    "s3:GetBucketAcl",
    "s3:GetBucketCors",
    "s3:GetBucketLogging",
    "s3:GetBucketObjectLockConfiguration",
    "s3:GetBucketPolicy",
    "s3:GetBucketPublicAccessBlock",
    "s3:GetBucketRequestPayment",
    "s3:GetBucketTagging",
    "s3:GetBucketVersioning",
    "s3:GetBucketWebsite",
    "s3:GetEncryptionConfiguration",
    "s3:GetLifecycleConfiguration",
    "s3:GetObject",
    "s3:GetReplicationConfiguration",
    "s3:ListBucket",
    "s3:PutBucketLogging",
    "s3:PutBucketObjectLockConfiguration",
    "s3:PutBucketPolicy",
    "s3:PutBucketPublicAccessBlock",
    "s3:PutBucketTagging",
    "s3:PutBucketVersioning",
    "s3:PutEncryptionConfiguration",
    "s3:PutLifecycleConfiguration",
    "s3:PutObject"
   ],
   "Resource": [
    "arn:aws:s3:::nest-*-terraform-state*",
    "arn:aws:s3:::nest-*-terraform-state*/*"
   ]
  },
  {
   "Sid": "KMSCreateManagement",
   "Effect": "Allow",
   "Action": [
    "kms:CreateKey",
    "kms:ListAliases",
    "kms:ListKeys"
   ],
   "Resource": "*"
  },
  {
   "Sid": "KMSManagement",
   "Effect": "Allow",
   "Action": [
    "kms:CreateAlias",
    "kms:CreateGrant",
    "kms:DeleteAlias",
    "kms:DescribeKey",
    "kms:DisableKeyRotation",
    "kms:EnableKeyRotation",
    "kms:GetKeyPolicy",
    "kms:GetKeyRotationStatus",
    "kms:ListResourceTags",
    "kms:PutKeyPolicy",
    "kms:ScheduleKeyDeletion",
    "kms:TagResource",
    "kms:UntagResource",
    "kms:UpdateAlias",
    "kms:UpdateKeyDescription"
   ],
   "Resource": "AWS_BACKEND_KMS_KEY_ARN"
  },
  {
   "Sid": "GitHubOIDCProviderManagement",
   "Effect": "Allow",
   "Action": [
    "iam:AddClientIDToOpenIDConnectProvider",
    "iam:CreateOpenIDConnectProvider",
    "iam:DeleteOpenIDConnectProvider",
    "iam:GetOpenIDConnectProvider",
    "iam:RemoveClientIDFromOpenIDConnectProvider",
    "iam:TagOpenIDConnectProvider",
    "iam:UntagOpenIDConnectProvider",
    "iam:UpdateOpenIDConnectProviderThumbprint"
   ],
   "Resource": "arn:aws:iam::AWS_ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
  },
  {
   "Sid": "BootstrapRoleManagement",
   "Effect": "Allow",
   "Action": [
    "iam:CreateRole",
    "iam:DeleteRole",
    "iam:DeleteRolePolicy",
    "iam:GetRole",
    "iam:GetRolePolicy",
    "iam:ListAttachedRolePolicies",
    "iam:ListInstanceProfilesForRole",
    "iam:ListRolePolicies",
    "iam:PutRolePolicy",
    "iam:TagRole",
    "iam:UntagRole",
    "iam:UpdateAssumeRolePolicy",
    "iam:UpdateRole"
   ],
   "Resource": "arn:aws:iam::AWS_ACCOUNT_ID:role/nest-*-bootstrap"
  },
  {
   "Sid": "S3StateLock",
   "Effect": "Allow",
   "Action": "s3:DeleteObject",
   "Resource": "arn:aws:s3:::nest-meta-terraform-state-*/*"
  },
  {
   "Sid": "KMSStateAccess",
   "Effect": "Allow",
   "Action": [
    "kms:Decrypt",
    "kms:GenerateDataKey"
   ],
   "Resource": "AWS_META_STATE_KMS_KEY_ARN"
  }
 ]
}
```

> [!NOTE]
>
> - The last two statements let the stack keep its own state in the `nest-meta-terraform-state-*` bucket.
>   `AWS_META_STATE_KMS_KEY_ARN` is `kms_key_arns["meta"]` from the output; add them after the first `tofu apply`.
> - The GitHub OIDC provider is account-wide, and an account can hold only one for `token.actions.githubusercontent.com`.
>   If the account already has it, import it before applying:
>   `tofu import aws_iam_openid_connect_provider.github arn:aws:iam::AWS_ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com`

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
| ---- | ------- |
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | ~> 1.13.0 |
| <a name="requirement_aws"></a> [aws](#requirement\_aws) | ~> 6.73.0 |
| <a name="requirement_random"></a> [random](#requirement\_random) | ~> 3.9.0 |

## Providers

| Name | Version |
| ---- | ------- |
| <a name="provider_aws"></a> [aws](#provider\_aws) | 6.73.0 |
| <a name="provider_random"></a> [random](#provider\_random) | 3.9.1 |

## Modules

| Name | Source | Version |
| ---- | ------ | ------- |
| <a name="module_kms"></a> [kms](#module\_kms) | ../modules/kms | n/a |

## Resources

| Name | Type |
| ---- | ---- |
| [aws_iam_openid_connect_provider.github](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_openid_connect_provider) | resource |
| [aws_iam_role.bootstrap](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role) | resource |
| [aws_iam_role_policy.bootstrap](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/iam_role_policy) | resource |
| [aws_s3_bucket.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket) | resource |
| [aws_s3_bucket.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket) | resource |
| [aws_s3_bucket_lifecycle_configuration.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_lifecycle_configuration) | resource |
| [aws_s3_bucket_lifecycle_configuration.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_lifecycle_configuration) | resource |
| [aws_s3_bucket_logging.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_logging) | resource |
| [aws_s3_bucket_object_lock_configuration.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_object_lock_configuration) | resource |
| [aws_s3_bucket_policy.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_policy) | resource |
| [aws_s3_bucket_policy.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_policy) | resource |
| [aws_s3_bucket_public_access_block.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_public_access_block) | resource |
| [aws_s3_bucket_public_access_block.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_public_access_block) | resource |
| [aws_s3_bucket_server_side_encryption_configuration.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_server_side_encryption_configuration) | resource |
| [aws_s3_bucket_server_side_encryption_configuration.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_server_side_encryption_configuration) | resource |
| [aws_s3_bucket_versioning.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_versioning) | resource |
| [aws_s3_bucket_versioning.state](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_versioning) | resource |
| [random_id.suffix](https://registry.terraform.io/providers/hashicorp/random/latest/docs/resources/id) | resource |
| [aws_caller_identity.current](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/caller_identity) | data source |
| [aws_iam_policy_document.bootstrap](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.logs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |
| [aws_iam_policy_document.state_https_only](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/data-sources/iam_policy_document) | data source |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| <a name="input_abort_incomplete_multipart_upload_days"></a> [abort\_incomplete\_multipart\_upload\_days](#input\_abort\_incomplete\_multipart\_upload\_days) | The number of days after which an incomplete multipart upload is aborted. | `number` | `7` | no |
| <a name="input_append_random_resource_name_suffix"></a> [append\_random\_resource\_name\_suffix](#input\_append\_random\_resource\_name\_suffix) | Whether to append a random hex suffix to resource names. | `bool` | `true` | no |
| <a name="input_aws_region"></a> [aws\_region](#input\_aws\_region) | The AWS region to deploy resources in. | `string` | `"us-east-2"` | no |
| <a name="input_expire_log_days"></a> [expire\_log\_days](#input\_expire\_log\_days) | The number of days to expire logs after. | `number` | `90` | no |
| <a name="input_github_repository"></a> [github\_repository](#input\_github\_repository) | The GitHub repository (owner/name) whose workflows may assume the bootstrap roles through OIDC. | `string` | `"OWASP/Nest"` | no |
| <a name="input_noncurrent_version_expiration_days"></a> [noncurrent\_version\_expiration\_days](#input\_noncurrent\_version\_expiration\_days) | The number of days an object is noncurrent before it is expired. | `number` | `30` | no |
| <a name="input_project_name"></a> [project\_name](#input\_project\_name) | The name of the project. | `string` | `"nest"` | no |
| <a name="input_s3_use_path_style"></a> [s3\_use\_path\_style](#input\_s3\_use\_path\_style) | Use path-style S3 addressing. | `bool` | `false` | no |
| <a name="input_state_environments"></a> [state\_environments](#input\_state\_environments) | A list of environments to create separate state buckets for; `meta` holds this stack's own state. | `list(string)` | <pre>[<br/>  "meta",<br/>  "production",<br/>  "staging"<br/>]</pre> | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| <a name="output_bootstrap_role_arns"></a> [bootstrap\_role\_arns](#output\_bootstrap\_role\_arns) | The ARNs of the per-environment roles assumed by the CI/CD bootstrap job. |
| <a name="output_github_oidc_provider_arn"></a> [github\_oidc\_provider\_arn](#output\_github\_oidc\_provider\_arn) | The ARN of the account's GitHub Actions OIDC provider. |
| <a name="output_kms_key_aliases"></a> [kms\_key\_aliases](#output\_kms\_key\_aliases) | The aliases of the per-environment KMS keys for OpenTofu state encryption. |
| <a name="output_kms_key_arns"></a> [kms\_key\_arns](#output\_kms\_key\_arns) | The ARNs of the per-environment KMS keys for OpenTofu state encryption. |
| <a name="output_state_bucket_names"></a> [state\_bucket\_names](#output\_state\_bucket\_names) | The names of the S3 buckets for OpenTofu state: one per environment, `bootstrap-<environment>` for each environment's bootstrap state and `meta` for this stack's own state. |
<!-- END_TF_DOCS -->
