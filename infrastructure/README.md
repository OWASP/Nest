# Infrastructure

This document provides instructions on how to setup the infrastructure for this project.

## Prerequisites

Ensure you have the following setup/installed:

- Setup Project: [CONTRIBUTING.md](https://github.com/OWASP/Nest/blob/main/CONTRIBUTING.md)
- Terraform: [Terraform Documentation](https://developer.hashicorp.com/terraform/docs)
- AWS CLI: [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
- An AWS account.
Note: Refer to the respective `README.md` files for more information.

## External Documentation

- [OWASP Nest DeepWiki](https://deepwiki.com/OWASP/Nest/4.3-aws-infrastructure)

## Setting up the infrastructure

Follow these steps to set up the infrastructure:

> [!NOTE]
> All change directory (`cd`) commands are relative to the project root.

1. **Setup State (one-time setup)**:

- Prerequisite: Create a `nest-state` IAM user with the policies defined in `infrastructure/state/README.md`.

- Navigate to the state directory:

    ```bash
    cd infrastructure/state/
    ```

  > [!NOTE]
  > Optionally change the region: set `aws_region` in a `.tfvars` file.

- Initialize Terraform if needed:

    ```bash
    terraform init
    ```

- Apply the changes to create the state resources:

    ```bash
    terraform apply
    ```

  > [!NOTE]
  > Copy the state bucket names from the output.
  > It is recommended to not destroy the state resources unless absolutely necessary.

1. **Bootstrap IAM Role**:

- Prerequisite: Create a `nest-bootstrap` IAM user with the policies defined in `infrastructure/bootstrap/README.md`.

- Navigate to the bootstrap directory:

    ```bash
    cd infrastructure/bootstrap/
    ```

  > [!NOTE]
  > The following steps bootstrap the **staging** environment's IAM role. Bootstrapping **production** requires identical steps using the production-specific files (`terraform.production.tfbackend.example` and `terraform.production.tfvars.example`).

- Copy the example files into your local configuration files (for staging):

    ```bash
    cp terraform.staging.tfbackend.example terraform.tfbackend
    cp terraform.staging.tfvars.example terraform.tfvars
    ```

  > [!NOTE]
  > - Update `REPLACE_WITH_TF_STATE_BUCKET_NAME` in `terraform.tfbackend` with the name of the state bucket (`state_bucket_names["bootstrap"]`) created in the state creation step.
  > - Update `AWS_ROLE_EXTERNAL_ID` in `terraform.tfvars` with a randomly generated ID of your choice.
  > - This ID is required when configuring the main infrastructure profile in the next step.

- Initialize Terraform if needed:

    ```bash
    terraform init -backend-config=terraform.tfbackend
    ```

- Apply the changes to create the bootstrap resources:

    ```bash
    terraform apply
    ```

1. **Setup Main Infrastructure (staging)**:

> [!NOTE]
> This document has steps to deploy the `staging` environment.

Prerequisite: Create a `nest-staging` IAM user with the policies defined in `infrastructure/live/README.md`.
This user must assume the role `nest-staging-terraform` created in the bootstrap step.
To do this locally:

- Create a new profile at `~/.aws/credentials`:

    ```bash
    [nest-staging-identity]
    aws_access_key_id = AWS_ACCESS_KEY_ID
    aws_secret_access_key = AWS_SECRET_ACCESS_KEY
    ```

- Create a new profile at `~/.aws/config`:

    > [!NOTE]
    > Use the previously generated `AWS_ROLE_EXTERNAL_ID`.

    ```bash
    [profile nest-staging]
    external_id = AWS_ROLE_EXTERNAL_ID
    role_arn = arn:aws:iam::AWS_ACCOUNT_ID:role/nest-staging-terraform
    source_profile = nest-staging-identity
    ```

    Use this profile for all `staging` related terraform commands.

- Navigate to the main infrastructure directory:

    ```bash
    cd infrastructure/live/
    ```

- Copy the contents from the template file into your new local terraform variables file:

    ```bash
    cp terraform.staging.tfvars.example terraform.tfvars
    ```

- Copy the contents from the template file into your new local terraform backend file:

    ```bash
    cp terraform.staging.tfbackend.example terraform.tfbackend
    ```

  > [!NOTE]
  > Update the state bucket name in `terraform.tfbackend` with the name of the state bucket created in the previous step.
  > Update `backend_image_tag` and `frontend_image_tag` variables with a unique tag (for example, a commit SHA or timestamp); do not reuse `latest` when tags are immutable.
  > Update defaults (e.g. `region`) as needed.

- Initialize Terraform with the backend configuration:

    ```bash
    terraform init -backend-config=terraform.tfbackend
    ```

- Apply the changes to create the main infrastructure using the command:

    ```bash
    terraform apply
    ```

1. **Populate Secrets**

- Visit the AWS Console > Systems Manager > Parameter Store.
- Populate all `DJANGO_*` secrets that have `to-be-set-in-aws-console` value.

## Populate ECR Repositories

ECR Repositories are used to store images used by ECS (Frontend + Backend + Scheduled Tasks)

> [!NOTE]
> Ensure you are in the project root.

1. **Login to ECR**:

- Login to the Elastic Container Registry using the following command:

    > [!WARNING]
    > Configure a credential helper instead of using following command to login.

    ```bash
    aws ecr get-login-password --region AWS_REGION | docker login --username AWS --password-stdin AWS_ACCOUNT_ID.dkr.ecr.AWS_REGION.amazonaws.com
    ```

1. **Upload backend image to ECR**:

> [!NOTE]
> The `latest` tag is used in these example commands. ECR repository tags are `IMMUTABLE`.
> Pushing images with an existing tag will fail.

- Build the backend image using the following command:

    ```bash
    docker build -t nest-staging-backend:latest --target backend -f docker/backend/Dockerfile backend/
    ```

- Tag the image:

    ```bash
    docker tag nest-staging-backend:latest AWS_ACCOUNT_ID.dkr.ecr.AWS_REGION.amazonaws.com/nest-staging-backend:latest
    ```

- Push the image:

    ```bash
    docker push AWS_ACCOUNT_ID.dkr.ecr.AWS_REGION.amazonaws.com/nest-staging-backend:latest
    ```

1. **Upload frontend image to ECR**:

> [!NOTE]
> The `latest` tag is used in these example commands. ECR repository tags are `IMMUTABLE`.
> Pushing images with an existing tag will fail.

- Build the frontend image using the following command:

    > [!NOTE]
    > Make sure to update the frontend `.env` file with correct `NEXT_PUBLIC_*` variables.
    > These are injected at build time.

    ```bash
    docker build -t nest-staging-frontend:latest -f docker/frontend/Dockerfile frontend/
    ```

- Tag the image:

    ```bash
    docker tag nest-staging-frontend:latest AWS_ACCOUNT_ID.dkr.ecr.AWS_REGION.amazonaws.com/nest-staging-frontend:latest
    ```

- Push the image:

    ```bash
    docker push AWS_ACCOUNT_ID.dkr.ecr.AWS_REGION.amazonaws.com/nest-staging-frontend:latest
    ```

## Setup Database

### Roll out signed developer fixtures

The shared public bucket serves the fixture used by local development and CI. In the Terraform
deployment that manages this bucket, set `create_shared_data_bucket = true` in
`infrastructure/live/terraform.tfvars` and apply Terraform before publishing a signed fixture
or enabling verification. The staging example disables this flag by default. If another
deployment already manages the shared bucket, apply the policy and lifecycle changes there.

1. Choose the exact GitHub Actions workflow identity approved to publish the shared fixture.
2. From that workflow, sign the fixture with `cosign sign-blob --yes --bundle nest.dump.sigstore.json nest.dump`.
3. Place the bundle next to the dump in `backend/data`. With Cosign on `PATH` and
   `NEST_DUMP_SIGNING_IDENTITY` set to the approved identity, run `make upload-nest-dump`.
   The publisher verifies the pair, uploads the bundle, and records its S3 version on the dump.
4. Set the GitHub repository variable `NEST_DUMP_SIGNING_IDENTITY` to the same identity for CI.
   For local use, export the variable before running `make load-data`. Verification runs on
   each load, including when the existing ETag matches.

Use the signed upload command for subsequent releases. A failed archive upload leaves the
previous archive pointing at its original bundle version under `signatures/`. The bucket's
expiration rule applies to archive versions and retains signature versions. If restore verification
fails, check that the archive was published with the approved signer and that its bundle version
is readable.

### Load data into an environment

Migrate and load data into the new database.

1. **Upload `nest.dump`**

- `module.storage` creates the fixtures bucket to store `nest.dump`. This bucket is used to populate the database in upcoming steps.
- Upload `nest.dump` to this bucket (Run `make fetch-nest-dump` in project root to get one).
- **CLI** (after `cd infrastructure/live`):

    ```bash
    aws s3 cp ../../backend/data/nest.dump "s3://$(terraform output -raw fixtures_bucket_name)/nest.dump"
    ```

1. **Run ECS Tasks**:

Run the following commands to execute ECS tasks with the correct network configuration:

> [!NOTE]
> Ensure you are in the `infrastructure/live` directory.

1. Set variables from Terraform outputs

> [!NOTE]
> Ensure you have `jq` installed.

```bash
CLUSTER=$(terraform output -raw tasks_cluster_name)
SECURITY_GROUP=$(terraform output -raw tasks_security_group_id)
SUBNETS=$(terraform output -json tasks_subnet_ids | jq -r 'join(",")')
```

> [!NOTE]
> Replace `AWS_REGION` in each command with appropriate region.
> Please wait for a task to be complete before running the next task.
> To view the status of a task, use the AWS Console.

1. Run migrate task and wait for it to be complete:

```bash
aws ecs run-task \
  --cluster "$CLUSTER" \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$SUBNETS],securityGroups=[$SECURITY_GROUP],assignPublicIp=DISABLED}" \
  --task-definition nest-staging-migrate \
  --region AWS_REGION
```

1. Run load-data task and wait for it to be complete:

```bash
aws ecs run-task \
  --cluster "$CLUSTER" \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$SUBNETS],securityGroups=[$SECURITY_GROUP],assignPublicIp=DISABLED}" \
  --task-definition nest-staging-load-data \
  --region AWS_REGION
```

1. Run index-data task and wait for it to be complete:

```bash
aws ecs run-task \
  --cluster "$CLUSTER" \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$SUBNETS],securityGroups=[$SECURITY_GROUP],assignPublicIp=DISABLED}" \
  --task-definition nest-staging-index-data \
  --region AWS_REGION
```

<details>
<summary>Manual AWS Console Instructions (Alternative)</summary>

- Head over to Elastic Container Service in the AWS Console.
- Click on `nest-staging-migrate` in `Task Definitions` section.
- Select the task definition revision.
- Click Deploy > Run Task.
- Use the following configuration:
  - Environment: Cluster: `nest-staging-tasks-cluster`
  - Networking:
    - VPC: `nest-staging-vpc`
    - Subnets: Choose a private subnet.
    - Security group name: select the ECS security group (e.g. `nest-staging-tasks-sg`).
    - Public IP: Turned off.
- Click "Create"
- The task is now running... Click on the task ID to view Logs, Status, etc.
- Follow the same steps for `nest-staging-load-data` and `nest-staging-index-data`.

</details>

## Configure Domain

1. **Validate ACM Certificate**:

- Get the DNS validation records:

    ```bash
    terraform output acm_certificate_domain_validation_options
    ```

- Add the CNAME records to your DNS provider.

- Wait some time and run `terraform apply` to check if the certificate status has changed to `ISSUED`:

    ```bash
    terraform apply
    ```

- Add a CNAME record and point the domain to the frontend ALB.

## Redeploy Frontend and Backend

1. **Configure Frontend Parameters**:

- Update the frontend server (`NEXT_SERVER_*`) parameters using the backend ALB URL from Terraform outputs.
- Populate all `DJANGO_*` parameters that have `to-be-set-in-aws-console` value.

1. **Restart Backend ECS Tasks**:

- Force a new deployment to pick up the updated configuration:

    ```bash
    aws ecs update-service \
        --cluster nest-staging-backend-cluster \
        --service nest-staging-backend-service \
        --force-new-deployment \
        --region AWS_REGION
    ```

1. **Restart Frontend ECS Tasks**:

- Force a new deployment to pick up the updated configuration:

    ```bash
    aws ecs update-service \
        --cluster nest-staging-frontend-cluster \
        --service nest-staging-frontend-service \
        --force-new-deployment \
        --region AWS_REGION
    ```

## Testing

Local Make targets use Docker (like backend). CI runs Poetry + Terraform directly on the runner for speed (cached plugins/venv, no image build).

The Terraform CLI version is pinned via the `hashicorp/terraform` image digest in `docker/code-checks/Dockerfile` and `docker/infrastructure/Dockerfile.tests` (keep those in sync; Dependabot tracks both). CI installs the same tag via `setup-terraform-environment`. Run `make check-terraform-version` to verify module `required_version` constraints match the pin.

### Unit Testing

These tests use a mock AWS provider and validate variable constraints, name formatting, and structure without creating actual cloud resources or contacting any APIs.

Locally, `make test-infrastructure-unit` builds the shared `nest-test-infrastructure` image from `docker/infrastructure/Dockerfile.tests` (Poetry + Terraform), mounts `bootstrap`, `live`, `modules`, `scripts`, `state`, and `tests` from the host, and runs:

1. The runner's pytest suite
2. Terraform unit tests via `python -m scripts.run_tests --unit`

```bash
make test-infrastructure-unit
```

Rebuild the image when `infrastructure/poetry.lock` (or Terraform version) changes; source edits do not require a rebuild.

### Integration Testing (with LocalStack)

Integration tests deploy resources against LocalStack to verify IAM policies, SSM/KMS interactions, and resource wiring. Locally, `make test-infrastructure-integration` reuses `nest-test-infrastructure`, starts LocalStack via Compose, and runs `--integration`.

#### Prerequisite

- Docker running locally
- `LOCALSTACK_AUTH_TOKEN` set (if unset, the Make target skips integration tests)

```bash
export LOCALSTACK_AUTH_TOKEN="<your_auth_token>"
make test-infrastructure-integration
```

### Run All Infrastructure Tests

`make test-infrastructure` runs unit tests, then integration tests when `LOCALSTACK_AUTH_TOKEN` is set.

```bash
make test-infrastructure
```

## Cleaning Up

- Ensure all buckets and ECR repositories are empty.

> [!NOTE]
> Some resources have `prevent_destroy` set to `true`. Please set it to `false` before destruction.

- To destroy Terraform infrastructure:

  ```bash
  terraform destroy
  ```

## Provider version pins

Every Terraform module under `infrastructure/` (roots and children) declares
specific provider version constraints in `required_providers` using pessimistic
pins (for example `~> 6.53.0`), matching Nest's explicit dependency style
elsewhere. Dependabot updates these pins across `infrastructure/**/*`; keep
root and child pins for the same provider in sync. Consistency is asserted by
`infrastructure/tests/provider_pins_test.py` (run via pytest / unit tests).

## Documentation

Documentation is generated using [terraform-docs](https://github.com/terraform-docs/terraform-docs).
