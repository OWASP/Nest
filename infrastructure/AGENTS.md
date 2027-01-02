# Infrastructure

Follow the [repository guide](../AGENTS.md). Update this guide when a change alters how contributors migrate state, deploy, or test infrastructure. See the [infrastructure README](README.md) for setup and deployment procedures.

## OpenTofu roots

| Directory | Responsibility |
| --- | --- |
| [state/](state/) | S3 state storage and its encryption keys |
| [bootstrap/](bootstrap/) | OpenTofu deployment role and permissions, with separate state for staging and production |
| [live/](live/) | Application resources for each environment, composed from reusable modules |
| [modules/](modules/) | Reusable resources, including networking, ECS services and tasks, storage, and parameters |

Start with the call site in the relevant root when changing a module input or output. Keep shared resource behavior in the module and environment-specific values in the appropriate root configuration. Update the tracked example variable and backend files if the setup procedure changes. Keep credentials and actual OpenTofu state out of the diff.

When adding an AWS resource, check that the [deployment role policies](bootstrap/main.tf) grant OpenTofu the access it needs to manage that resource. Add only missing actions and scope them to the affected resources wherever AWS supports it.

## State migrations

- For a resource or module address change within one state, use a `moved` block. In a comment directly above it, record the current production release and the latest staging deployment for the affected environments. State that the block can be removed once a subsequent deployment in each affected environment has successfully applied the move.
- Transferring ownership between separate states requires a coordinated removal from the source state and import into the destination state. Confirm the two state keys with the contributor. Review both plans for unintended creates, destroys, or replacements, especially for databases, buckets, and networking.
- Preserve deletion protection and environment-specific state keys during refactors. Live plans, applies, imports, and state operations use real infrastructure. Run a `tofu` command that reads or writes a real backend only when the contributor explicitly directs it. This covers `plan`, `apply`, `destroy`, `import`, `init -migrate-state`, `state`, `taint`, and `force-unlock`. Use the test workflows below for routine validation.

## ECS deployment and permissions

- Trace changed environment settings from the application to the [parameter module](modules/parameters/) and its [live wiring](live/main.tf). Check the ECS execution role for parameter and secret retrieval, and the task role for AWS access by the running application. For scheduled work, check the [task definitions](modules/tasks/).
- [Deployment](../.github/workflows/run-deploy.yaml) reads OpenTofu outputs for ECS services, task networking, and one-off tasks. Check those consumers when renaming outputs or resources. Preserve release image verification and the migrate task exit check that runs before indexing.

## OpenTofu tests

- Put OpenTofu test cases in the owning module, bootstrap, or state `tests/` directory. Follow the [test runner's discovery rules](scripts/opentofu_tests.py) and existing `unit.tftest.hcl` and `integration.tftest.hcl` files. Unit tests use mock providers for resource wiring and constraints. Integration tests use LocalStack for interactions across AWS resources, such as IAM, SSM, and KMS.
- From the repository root, use `make test-infrastructure-unit` for the Python runner tests and mocked OpenTofu tests. Use `make test-infrastructure-integration` for the LocalStack suite. If `LOCALSTACK_AUTH_TOKEN` is unset, the integration target exits after printing a skip message. Report that as skipped. The [integration runner](scripts/localstack.py) handles temporary test overrides for protected resources.

## Version pins and generated documentation

- When changing the OpenTofu image pin, keep the [code-checks image](../docker/code-checks/Dockerfile) and [test image](../docker/infrastructure/Dockerfile.tests) pins in sync and run `make check-opentofu-version`. Keep AWS and random provider constraints consistent across roots and modules. Review the affected lockfiles and see the [provider pin test](tests/provider_pins_test.py).
- When changing module inputs, outputs, or providers, regenerate the README sections owned by [terraform-docs](.terraform-docs.yaml) using the [pre-commit hook](../.pre-commit-config.yaml). Review those changes alongside the OpenTofu diff.
