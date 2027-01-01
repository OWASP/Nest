# Contributing to Nest

Thank you for considering contributing to the **OWASP Nest** project! This document provides guidelines to help you get started.

## About the Project

Nest is a full-stack web application built using:

- **Backend**: Python, Django
- **Frontend**: TypeScript, Next.js, React, Tailwind CSS
- **Search**: Algolia

The project uses a **containerized approach** for both development and production environments. Docker is required to run Nest locally.

## Prerequisites

Before contributing, ensure you have the following installed:

1. [Docker](https://docs.docker.com/engine/install/) for running the Nest containers and local code quality checks and tests (e.g. `make check`, `make test`).
2. [GNU Make](https://www.gnu.org/software/make/) **4.0+** for running project targets (`make --version`).
3. [Bash](https://www.gnu.org/software/bash/) for running Make recipes (`bash --version`).

Optional steps for Windows:

1. [WSL](https://learn.microsoft.com/en-us/windows/wsl/install) (Windows Subsystem for Linux) for Windows users to enable Linux compatibility
   1. The `make run` command requires WSL to function properly. Make sure WSL is installed and configured on your system.
   1. You must use WSL terminal (not Windows PowerShell) otherwise there is no guarantee that Nest development environment will be set up as intended. You can enter the Linux environment by running `wsl`. Please do not report any issues if you use PowerShell for running the commands -- it's not the intended way to run Nest locally so the errors will not be accepted as bugs.
   1. Ensure WSL integration is enabled in Docker Desktop settings by checking `Resources -- WSL integration` in Docker application settings.
   1. Cloning or running the project under `/mnt/c` (the Windows C: drive) can lead to significant performance degradation and Docker permission issues.

## Starring the Project

[![GitHub stars](https://img.shields.io/github/stars/OWASP/Nest?style=social)](https://github.com/OWASP/Nest)

## Forking the Repository

[![GitHub forks](https://img.shields.io/github/forks/OWASP/Nest?style=social)](https://github.com/OWASP/Nest/fork)

## External Documentation

- [OWASP Nest DeepWiki](https://deepwiki.com/OWASP/Nest)
- [OWASP Nest ReadTheDocs](https://owasp-nest.readthedocs.io/latest/)

## Environment Variables

For detailed descriptions of all environment variables, see:

- **Backend**: [backend/README.md](https://github.com/OWASP/Nest/blob/main/backend/README.md#environment-variables)
- **Frontend**: [frontend/README.md](https://github.com/OWASP/Nest/blob/main/frontend/README.md#environment-variables)

## Setting up the Project

Follow these steps to set up the OWASP Nest application:

1. **Clone the Repository**:

   - Clone the repository code from your GitHub account using the following command:

     ```bash
     git clone https://github.com/<your-account>/<nest-fork>
     ```

1. **Create Environment Files**:

   - Copy the contents from the template file into your new backend local environment file:

     ```bash
     cp backend/.env.example backend/.env
     ```

   - Copy the contents from the template file into your new frontend local environment file:

     ```bash
     cp frontend/.env.example frontend/.env
     ```

Ensure that all `.env` files are saved in **UTF-8 format without BOM (Byte Order Mark)**. This is crucial to prevent "Unexpected character" errors during application execution or Docker image building.

**Please note you might need to restart the application in order to apply any `.env` file changes.**

1. **Configure Django Secret Key**:

   - The backend requires `DJANGO_SECRET_KEY` before it can start. The example file leaves this empty — you must set it yourself.
   - Generate a value by running:

     ```bash
     openssl rand -base64 32
     ```

   - Update your `backend/.env` file:

     ```plaintext
     DJANGO_SECRET_KEY=<output-from-openssl-command>
     ```

1. **Set Up Algolia**:

   - Go to [Algolia](https://www.algolia.com/) and create a free account.
   - An Algolia app is automatically created for you when you sign up.
   - During the sign up process, you may be asked to import data. You can skip this step.
   - Update your `backend/.env` file with the following keys from your Algolia app (use **write** API key for backend):

   ```plaintext
   DJANGO_ALGOLIA_APPLICATION_ID=<your-algolia-application-id>
   DJANGO_ALGOLIA_WRITE_API_KEY=<your-algolia-write-api-key>
   ```

   - Note: The default write API key should have index write permissions (addObject permission). If you do not use the default write API key, ensure that your API key has this permission.
   - If you encounter any issues, you can refer directly to Algolia's [documentation](https://www.algolia.com/doc/guides/getting-started/quick-start/)

1. **Getting Started**:

   - To see all available commands and their descriptions, run:

     ```bash
     make help
     ```

   - This will print a list of all make targets you can use during development.

1. **Run the Application**:

   - In your terminal, navigate to the project root directory (not `backend` and not `frontend` subdirectories -- you need the project root directory) Nest has backend and frontend related makefiles in corresponding directories and all of them are included in the main [makefile](https://github.com/OWASP/Nest/blob/main/makefile) in the project root directory. Run the following command to start the application:

     ```bash
     make run
     ```

   - Leave this terminal session running and wait until you see that [Nest local](http://localhost:8000/api/v0) is responding.
   - Please note as we use containerized approach this command must be run in parallel to other Nest commands you may want to use. You need to keep it running in the current terminal and use another terminal session for your work.

1. **Load Initial Data**:

   - Make sure you have `gzip` installed on your machine.

   - Open a new terminal session and run the following command to populate the database with initial data from fixtures:

   ```bash
   make load-data
   ```

1. **Index Data**:

   - In the same terminal session, run the following command to index the data:

     ```bash
     make index-data
     ```

   - If you get an `Index ... does not exist` error, your Algolia app doesn't have the indexes yet. Create them with the following command, then run `make index-data` again:

     ```bash
     docker exec -i nest-backend python manage.py algolia_applysettings
     ```

     This can take several minutes, because it waits for Algolia to confirm each index.

   - If indexing times out, run the indexing commands directly with a smaller batch size instead of `make index-data`:

     ```bash
     docker exec -i nest-backend python manage.py algolia_reindex --batchsize 100 && \
     docker exec -i nest-backend python manage.py algolia_update_replicas && \
     docker exec -i nest-backend python manage.py algolia_update_synonyms
     ```

1. **Verify API Endpoints**:
   - Check the following endpoints availability:
     - [API](http://localhost:8000/api/v0/)
     - [GraphQL](http://localhost:8000/graphql/)

### Optional Steps

#### GitHub OAuth Setup

If you want to use the "Sign in with GitHub" feature locally, you need to register a GitHub OAuth App and update your `frontend/.env` with real credentials. Without this, clicking "Sign in with GitHub" will result in a GitHub 404 error because the placeholder `client_id=your-github-client-id` is invalid.

1. Go to [GitHub Developer Settings → OAuth Apps](https://github.com/settings/developers) and click **"New OAuth App"**.
1. Fill in the form with the following values:

   | Field | Value |
   | --- | --- |
   | Application name | `OWASP Nest Local` (or any name you prefer) |
   | Homepage URL | `http://localhost:3000` |
   | Authorization callback URL | `http://localhost:3000/api/auth/callback/github` |

1. Click **"Register application"**.
1. On the next page, copy the **Client ID** and click **"Generate a new client secret"** to obtain a **Client Secret**.
1. Generate a secure `NEXTAUTH_SECRET` by running:

   ```bash
   openssl rand -base64 32
   ```

1. Open your `frontend/.env` file and update the following values with the credentials you just obtained:

   ```plaintext
   NEXTAUTH_SECRET=<output-from-openssl-command>
   NEXT_SERVER_GITHUB_CLIENT_ID=<your-github-client-id>
   NEXT_SERVER_GITHUB_CLIENT_SECRET=<your-github-client-secret>
   ```

1. Restart the application to apply the changes:

   ```bash
   make run
   ```

#### GitHub Data Fetch

If you plan to fetch GitHub OWASP data locally, follow these additional steps:

1. **Create a Super User**:

   - Run the following command to create a super user for accessing the admin interface:

     ```bash
     make create-superuser
     ```

1. **Generate a GitHub Personal Access Token**:

   - Create a GitHub [personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens).

1. **Update Environment Variables with GitHub Token**:

   - Open `backend/.env` again and update it with your GitHub token:

     ```plaintext
     GITHUB_TOKEN=<your-github-token>
     ```

1. **Sync Local Database Data**:

   - Now you should be able to run the following command to sync your local database data with GitHub:

     ```bash
     make sync-data
     ```

#### NestBot Development

❗ **Never install your development Slack application in the OWASP Slack workspace.**
❗ **Doing so will interfere with OWASP Nest functionality and trigger unnecessary notifications to Slack admins.**
❗ **Always use a different workspace (create your own if needed).**

To set up the NestBot development environment, follow these steps:

1. **Set Up ngrok**:

   - Go to [ngrok](https://ngrok.com/) and create a free account.
   - Install and configure ngrok on your machine using these [instructions](https://ngrok.com/docs/getting-started/#step-1-install)
   - Create your static domain by simply going to [ngrok domains](https://dashboard.ngrok.com/domains)
   - Run the following commands to edit ngrok configuration:

     ```bash
     ngrok config edit
     ```

     ```plaintext
     agent:
         authtoken: <your-auth-token>
     tunnels:
         NestBot:
           addr: 8000
           proto: http
           hostname: <your-static-domain>
     ```

   - Now ngrok is all set, you access your local setup over internet, running the following command:

     ```bash
     ngrok start NestBot
     ```

1. **Update environment Variables with your NestBot Configuration**:

   - Update `backend/.env` with your Slack application tokens:

     - Bot User OAuth Token from `Settings -- Install App -- OAuth Tokens` section
     - Signing Secret from `Settings -- Basic Information -- App Credentials` section

     ```plaintext
     DJANGO_SLACK_BOT_TOKEN=<your-slack-bot-token>
     DJANGO_SLACK_SIGNING_SECRET=<your-slack-signing-secret>
     ```

1. **Set up Slack application**:
   - Configure your Slack application using [NestBot manifest file](https://github.com/OWASP/Nest/blob/main/backend/src/apps/slack/MANIFEST.yaml) (copy its contents and save it into `Features -- App Manifest`). Replace production URLs with your ngrok base URL for slash commands, event subscriptions, and interactivity sections (`request_url`) so Slack can deliver events and actions to your machine.
   - Reinstall your Slack application after making the changes using `Settings -- Install App` section.

##### Testing NestBot Locally

With `make run` and `ngrok start NestBot` running, smoke-test the integration — for example:

- Direct message: send a direct message to the bot in your Slack workspace.
- Channel mention: Add the bot to a channel and `@`-mention it.
- Or post a normal channel message when your app subscribes to the `message.channels` bot event.

To confirm Slack is reaching your machine, check the backend container logs.

> **Note:** Keep ngrok running while you test. Slack must use a publicly accessible URL to reach your local server.

#### Local Access to Internal Dashboards

When running the project locally, some UI sections are visible only if your user has the required backend roles configured via Django Admin. Follow the steps below to enable access during development.

##### Project Health Dashboard (Staff Access)

The Project Health Dashboard is visible only to users marked as staff.

###### Steps

1. **Start the backend server and open the Django Admin panel**:
   - [http://localhost:8000/a](http://localhost:8000/a)
   - Log in using your superuser credentials.

2. **Navigate to GitHub Users** and open your user record.

3. **In the Permissions section, enable the custom `is_owasp_staff` field**:
   - Locate the `is_owasp_staff` checkbox and tick it.
   - Save the changes.

4. **Clear authentication cookies**:
   - Open [http://localhost:3000](http://localhost:3000)
   - Open browser DevTools → Application / Storage
   - Clear Cookies for the site
   - Refresh the page and sign in again with GitHub.

After logging in, the Project Health Dashboard will appear in the user menu, or you can navigate directly to:
[http://localhost:3000/projects/dashboard](http://localhost:3000/projects/dashboard)

##### Mentorship Portal ("My Mentorship")

The "My Mentorship" menu item is shown only if the user is a Project Leader or a Mentor.

###### Option 1: Grant access as a Project Leader (recommended)

1. **Open Django Admin**:
   - [http://localhost:8000/a](http://localhost:8000/a)
   - Navigate to **OWASP** → **Projects**.
2. **Open an existing project or create a test project**.
3. **In the `leaders_raw` field, add your exact GitHub username**.
4. **Save the project**.

###### Option 2: Grant access as a Mentor

1. Ensure you have logged into the frontend at least once (so your GitHub user exists in the database).
2. **Open Django Admin** → **Mentorship** → **Mentors**.
3. Click **Add Mentor**.
4. Select your GitHub user in the `github_user` field.
5. Fill in any required fields and save.

###### Refresh session

Role-based access is cached in the authentication cookie.

1. Open [http://localhost:3000](http://localhost:3000)
2. Clear Cookies for the site
3. Refresh and sign in again with GitHub

The "My Mentorship" option will now be visible in the user menu.

## Code Quality Checks

Nest enforces code quality standards to ensure consistency and maintainability. You can run automated checks locally before pushing your changes:

```bash
make check
```

This command runs static analysis only (no tests, no running application). Checks run inside the `nest-code-checks` Docker image (built on first use), so host Node, Python, pre-commit, OpenTofu, and TFLint installs are not required. It runs:

1. **Pre-commit** — repository hooks (formatting, linting, and other configured checks)
2. **Prettier** — formatting for repository source files covered by `.prettierignore` (read-only; see [Prettier](#prettier))
3. **ESLint** — lint for `e2e/` and `frontend/` (read-only; see [ESLint](#eslint))
4. **CSpell** — checks spelling over the repository

We utilize third-party tools such as CodeRabbit, GitHub Advanced Security, and SonarQube for code review, static analysis, and quality checks. As a contributor, it's your responsibility to address (mark as resolved) all issues and suggestions reported by these tools during your pull request review. If a suggestion is valid, please implement it; if not, you may mark it as resolved with a brief explanation. If you're uncertain about a particular suggestion, feel free to leave a comment optionally tagging project maintainer(s) you're working with for further guidance.

**Please note that your pull request will not be reviewed until all code quality checks pass and all automated suggestions have been addressed or resolved.**

### Prettier

Prettier runs from the **repository root**. `make prettier` is read-only — it fails if formatting is wrong and does not modify your working tree.

It formats JS/TS/JSON/CSS/HTML and similar files across the repository, excluding paths in `.prettierignore` (generated artifacts, caches, lockfiles, Markdown, YAML, `backend/static/`, `backend/templates/`, and other listed paths). Markdown and YAML are handled by pre-commit hooks instead.

| Situation | Command |
| --------- | ------- |
| Verify formatting before pushing (included in `make check`) | `make prettier` |
| Auto-fix formatting issues | `make prettier-fix` |

Equivalent `pnpm` commands (what CI runs on the host): `pnpm run format:check` (verify) and `pnpm run format` (fix). Locally, prefer `make prettier` / `make prettier-fix` so tooling comes from the code-checks image.

If `make prettier` fails, run `make prettier-fix` (or `make check-fix` for Prettier and ESLint together), review the diff, then run `make check` again.

### ESLint

ESLint runs from the **repository root**. `make eslint` is read-only — it fails if lint issues are found and does not modify your working tree.

It lints JavaScript and TypeScript in `frontend/` and `e2e/`. It loads `eslint.config.mjs` from the repository root automatically; that file is not linted.

| Situation | Command |
| --------- | ------- |
| Verify lint before pushing (included in `make check`) | `make eslint` |
| Auto-fix lint issues | `make eslint-fix` |

Equivalent `pnpm` commands (what CI runs on the host): `pnpm run lint:check` (verify) and `pnpm run lint` (fix). Locally, prefer `make eslint` / `make eslint-fix` so tooling comes from the code-checks image.

If `make eslint` fails, run `make eslint-fix` (or `make check-fix` for Prettier and ESLint together), review the diff, then run `make check` again.

### GraphQL types

Generated GraphQL TypeScript types live in `frontend/src/types/__generated__/`. They are **not** part of `make check`, `make test`, or CI because codegen introspects a **running backend** with GraphQL introspection enabled.

#### When to run

| Situation | Command |
| --------- | ------- |
| You changed the backend GraphQL schema or frontend operations | `make graphql-codegen` then commit generated files |
| You want to confirm committed types are current before opening a PR | `make graphql-codegen` then check `git status` / `git diff` under `frontend/src/types/__generated__/` |

#### Requirements

1. Start the Nest application (`make run`) so both `nest-backend` and `nest-frontend` are running.
2. Ensure GraphQL introspection is enabled on that backend.
3. Run commands from the repository root.
4. Optional: set `PUBLIC_API_URL` in the environment if the backend is not at `http://backend:8000` from the frontend container (for example `docker exec -e PUBLIC_API_URL=http://backend:9000 nest-frontend pnpm run graphql-codegen`).

Codegen runs inside `nest-frontend` (no host Node/pnpm install). Generated files are written to the bind-mounted `frontend/` tree on the host.

### Documentation

The documentation uses [Zensical](https://zensical.org/) and is available at
[http://localhost:8001](http://localhost:8001) when `make run` is running.
The shared configuration is `.zensical.toml`; its classic theme preserves the
existing templates and styles. `docs/serve.py` also watches included README
files, so changes outside `docs/src` refresh the preview.

Run the documentation tests with `make test-docs`.
These tests build a site with Mermaid diagrams, README includes, tags, and
search. CI runs them in their own job, separate from `make test`.
Production build tests keep the real theme, templates, CSS, logos, and privacy
settings. These tests use the `network` marker and download external assets.
After building the test image, run
`docker run --rm --network none nest-test-docs pytest -m 'not network'` for the fast tests
without network access.

## Testing

Our CI/CD pipelines automatically run tests against every Pull Request. You can run tests locally before submitting a PR:

```bash
make test
```

This command runs tests and checks that coverage threshold requirements are satisfied for both backend and frontend.
**Please note your PR won't be merged if it fails the code tests checks.**

Docker Compose volume-name enforcement runs only on the merge queue
(`merge_group`), not on ordinary pull-request CI. See
[docker-compose/README.md](https://github.com/OWASP/Nest/blob/main/docker-compose/README.md).

### Running Security Scan

Run local SAST, container image, and DAST scans with:

```bash
make security-scan
```

This command runs:

- SAST (Semgrep)
- Repository scanning for secrets, misconfigurations, and vulnerabilities (Trivy)
- Dependency scanning for known vulnerabilities (package audits, CVE Lite CLI, Trivy, and OSV-Scanner)
- Container image scans for backend and frontend
- DAST (ZAP baseline scan against the running frontend)

Findings are printed to the terminal for immediate review.

For addressing findings:

- Review the output for specific file paths and line numbers
- Follow the documentation links provided in the output for remediation guidance
- Use # NOSEMGREP to suppress confirmed false positives while adding a short comment explaining each suppression

#### Running CVE Lite CLI Dependency Checks

Run [CVE Lite CLI](https://owasp.github.io/cve-lite-cli/) from the repository root:

```bash
make security-dependency-vulnerability-check-cve-lite-cli
```

Locally, the command uses the code-checks Docker image; no host Node.js installation
or running Nest application is required. It scans the root, `cspell/`, `e2e/`, and
`frontend/` lockfiles, including development dependencies, and caches advisory
responses in `.cache/cve-lite/`. Online scans require access to OSV and the npm registry.

Terminal output includes all findings, direct and transitive dependency details,
and available remediation guidance. Review the suggested updates, apply appropriate
changes to the affected package, and run the scan again. The command does not modify
dependencies automatically.

The scan returns a nonzero exit code for medium or higher severity findings or
incomplete detection data, and continues checking the remaining lock files after a
failure. The same command and configuration run in CI, in the dependency vulnerability
check job, which follows the existing non-blocking dependency check policy. It is also
included in `make security-dependency-vulnerability-check`, `make security-dependency-scan`, and
`make security-scan`.

#### Running Compliance Checks Only

```bash
make compliance-check
```

This runs `make compliance-dependency-license-check`, which checks the licenses of runtime
dependencies using [Trivy](https://trivy.dev/) (`trivy rootfs --scanners=license`). It uses the
Trivy image pinned in `docker/trivy/Dockerfile`, the configuration in `.trivy.yaml` and the ignores
in `.trivyignore.yaml`. Runtime dependencies are what the production images ship: the backend `main`
and `video` Poetry groups and the frontend production dependencies. Development, test, docs,
infrastructure and tooling dependencies are not checked, and neither are the repository's own source
files.

Trivy reads licenses from installed package metadata, not from lock files, and it cannot tell
runtime packages from development ones. The command does not install anything: it scans
`backend/.venv` and `frontend/node_modules` and fails if either is missing. CI installs runtime
dependencies only; a local run scans whatever is installed, so with development dependencies it can
also report their licenses.

The check uses Trivy's default license classification. Forbidden, restricted, reciprocal and
unclassified licenses fail the check; notice, permissive and unencumbered licenses pass. The LGPL
and MPL license names listed under `license.ignored` in `.trivy.yaml` are accepted for all packages,
because dependencies are used unmodified. The match is by exact name, so a variant that is not
listed still fails. A package that declares no license at all is not reported, so check the license
of a new dependency yourself.

Use `licenses` in `.trivyignore.yaml` for a license that is compatible with the MIT license of this
project and that Trivy cannot classify. When a package offers several licenses, the most permissive
one applies, and the other alternatives that Trivy reports get an entry there too. Each entry needs
the license name exactly as Trivy reports it, path globs for the reviewed packages, and a statement
explaining why it is acceptable. Do not add entries without paths.

Dependencies already in use whose license is not compatible are listed at the end of that section
under "Known exceptions", each with a statement describing the restriction. Prefer replacing such a
dependency over adding a new exception.

CI runs `make compliance-dependency-license-check` in the Dependency license check job of
`run-dependency-checks`, after separate steps install the runtime dependencies into a fresh
checkout. The job fails when there are findings, and it follows the existing non-blocking dependency
check policy: the rest of the pipeline keeps running.

#### Running SAST Scans Only

```bash
make security-sast-scan
```

#### Running Repository Scans Only

```bash
make security-repository-scan
```

#### Running DAST Scan

Run ZAP against a live target. By default, the ZAP container reaches the
frontend running on the host at `http://localhost:3000` through
`http://host.docker.internal:3000`:

```bash
make security-dast-scan
```

Override the target with `ZAP_TARGET`, for example:

```bash
make security-dast-scan ZAP_TARGET=https://nest.owasp.dev
```

#### Running Image Scans Only

```bash
make security-image-scan
```

### Running e2e Tests

Playwright specs and their package live in the repository `e2e/` directory at the project root. Make targets for the stack are defined in `e2e/make/test.mk` (included from the repository root). Run the e2e suite with:

```bash
make test-e2e
```

This command automatically:

- Starts the database and backend containers
- Runs migrations and loads test data
- Executes the e2e tests
- Cleans up containers when done

To run e2e tests without initializing the database, use:

```bash
make e2e-test-no-db-init
```

For debugging, you can run the e2e backend separately:

```bash
make e2e-test-run-backend
```

Then load data manually in another terminal:

```bash
make e2e-load-data
```

For Playwright UI mode:

```bash
make e2e-test-ui
```

To run UI mode without the database initialized:

```bash
make e2e-test-ui-no-db-init
```

You can access the UI at [http://localhost:3800](http://localhost:3800).

### Running Fuzz Tests

Nest uses two complementary fuzzing layers:

- **API fuzz tests** (`make test-backend-fuzz`) run [Schemathesis](https://schemathesis.readthedocs.io/) against the REST and GraphQL APIs with a live backend, database, and cache.
- **ClusterFuzzLite** (`.github/workflows/cluster-fuzz-lite.yaml`) runs [Atheris](https://github.com/google/atheris) targets in CI from `backend/tests/cluster-fuzz-lite/apps/`, mirroring the production `src/apps/` layout (for example `slack/common/text.py` and `common/search/query_parser.py`). Seed inputs live in `.clusterfuzzlite/seed_corpora/` with the same layout.

Run the API fuzz tests with the following command:

```bash
make test-backend-fuzz
```

This command automatically:

- Starts the database and backend containers
- Runs migrations and loads test data
- Executes the fuzz tests
- Cleans up containers when done

For debugging, you can run the fuzz backend separately:

```bash
make backend-test-run-fuzz
```

Then load data manually in another terminal:

```bash
make backend-data-load-fuzz
```

ClusterFuzzLite runs on pull requests for 5 minutes and on a nightly schedule for 15 minutes; fuzz targets run in parallel during that window. Build integration lives in `.clusterfuzzlite/`; the workflow sets `language: python` (a `project.yaml` is not required for CI). ClusterFuzzLite dependencies are pinned in `backend/requirements/cluster-fuzz-lite.txt`, generated from `backend/requirements/cluster-fuzz-lite.in`. Regenerate hashed pip lockfiles after changing them:

```bash
make compile-requirements
```

### Test Coverage

- There is a **minimum test coverage requirement** for the **backend** code -- see [pyproject.toml](https://github.com/OWASP/Nest/blob/main/backend/pyproject.toml).
- There is a **minimum test coverage requirement** for the **frontend** code -- see [jest.config.ts](https://github.com/OWASP/Nest/blob/main/frontend/jest.config.ts).
- Ensure your changes do not drop the overall test coverage percentage.

If you are adding new functionality, include relevant test cases.

---

## Contributing Workflow

The following diagram illustrates the complete contribution workflow:

```mermaid
flowchart TD
    Start([Start]) --> CreateIssue[Create New Issue]
    Start --> FindIssue[Find Existing Issue]
    CreateIssue --> GetAssigned["**Get Assigned to Issue**<br/>PRs will be automatically<br/>closed if you're not assigned"]
    FindIssue --> GetAssigned
    GetAssigned --> ResolveIssue[**Resolve Issue**<br/>work on code/docs/tests updates]

    ResolveIssue --> RunChecks{**Run `make check-test`**<br/>locally! This is a required step -- you will not be assigned to new issues if you ignore this}
    RunChecks -->|Fails| WP1[ ]
    RunChecks -->|Passes| PushChanges[**Push Changes to<br/>GitHub Fork Branch**]
    WP1 -.-> ResolveIssue

    PushChanges --> HasPR{PR Exists?}
    HasPR -->|No| CreateDraftPR[Create Draft PR]
    HasPR -->|Yes| WaitAutoChecks[**Wait for Automated<br/>Checks to Finish**]
    CreateDraftPR --> WaitAutoChecks

    WaitAutoChecks --> CheckAutoTools{All **CodeRabbit and <br/>SonarQube** Comments<br/>Resolved?}
    CheckAutoTools -->|No| MarkDraft[Make Sure PR Is **Marked as a Draft**]
    CheckAutoTools -->|Yes| MarkReady[Mark PR as Ready<br/>for Review]
    MarkDraft --> WP2[ ]
    WP2 -.-> ResolveIssue

    MarkReady --> RequestReview[Request Review from<br/>Project Maintainers]
    RequestReview --> WaitMaintainer[Wait for Maintainers'<br/>Comments]

    WaitMaintainer --> HasMaintainerComments{**Maintainers' Comments<br/>Resolved**?}
    HasMaintainerComments -->|No| MarkDraft
    HasMaintainerComments -->|Yes| CheckCI{**CI/CD<br/>Passing?**}

    CheckCI -->|Yes| ReadyMerge([PR Ready for Merge])
    CheckCI -->|No| MarkDraft

    style Start fill:#4caf50,stroke:#2e7d32,stroke-width:2px,color:#ffffff
    style ReadyMerge fill:#4caf50,stroke:#2e7d32,stroke-width:2px,color:#ffffff
    style ResolveIssue fill:#ff9800,stroke:#f57c00,stroke-width:2px,color:#000000
    style RunChecks fill:#2196f3,stroke:#1565c0,stroke-width:2px,color:#ffffff
    style CheckAutoTools fill:#2196f3,stroke:#1565c0,stroke-width:2px,color:#ffffff
    style HasMaintainerComments fill:#2196f3,stroke:#1565c0,stroke-width:2px,color:#ffffff
    style CheckCI fill:#2196f3,stroke:#1565c0,stroke-width:2px,color:#ffffff
    style MarkDraft fill:#ff9800,stroke:#f57c00,stroke-width:2px,color:#000000
    style MarkReady fill:#4caf50,stroke:#2e7d32,stroke-width:2px,color:#ffffff
    style CreateDraftPR fill:#ff9800,stroke:#f57c00,stroke-width:2px,color:#000000
    style WP1 fill:transparent,stroke:transparent,color:transparent,width:0px,height:0px
    style WP2 fill:transparent,stroke:transparent,color:transparent,width:0px,height:0px

    linkStyle 0 stroke:#4caf50,stroke-width:2px
    linkStyle 1 stroke:#4caf50,stroke-width:2px
    linkStyle 2 stroke:#4caf50,stroke-width:2px
    linkStyle 3 stroke:#4caf50,stroke-width:2px
    linkStyle 4 stroke:#4caf50,stroke-width:2px
    linkStyle 5 stroke:#4caf50,stroke-width:2px
    linkStyle 6 stroke:#f44336,stroke-width:2px
    linkStyle 7 stroke:#4caf50,stroke-width:2px
    linkStyle 8 stroke:#f44336,stroke-width:2px
    linkStyle 9 stroke:#4caf50,stroke-width:2px
    linkStyle 10 stroke:#9e9e9e,stroke-width:2px
    linkStyle 11 stroke:#4caf50,stroke-width:2px
    linkStyle 12 stroke:#4caf50,stroke-width:2px
    linkStyle 13 stroke:#4caf50,stroke-width:2px
    linkStyle 14 stroke:#f44336,stroke-width:2px
    linkStyle 15 stroke:#4caf50,stroke-width:2px
    linkStyle 16 stroke:#f44336,stroke-width:2px
    linkStyle 17 stroke:#f44336,stroke-width:2px
    linkStyle 18 stroke:#4caf50,stroke-width:2px
    linkStyle 19 stroke:#4caf50,stroke-width:2px
    linkStyle 20 stroke:#4caf50,stroke-width:2px
    linkStyle 21 stroke:#f44336,stroke-width:2px
    linkStyle 22 stroke:#4caf50,stroke-width:2px
    linkStyle 23 stroke:#4caf50,stroke-width:2px
    linkStyle 24 stroke:#f44336,stroke-width:2px
```

### Keep Your Fork in Sync with Upstream

To avoid working on an outdated copy of Nest (and to reduce merge conflicts), contributors may find it helpful to keep their fork synchronized with the main OWASP Nest repository.

<details>
<summary>Setting up the upstream remote</summary>

If you haven't added the upstream remote yet, add it using:

```bash
git remote add upstream https://github.com/OWASP/Nest.git
```

Verify that the upstream remote has been added by running:

```bash
git remote -v
```

This should show both `origin` (your fork) and `upstream` (the main repository) remotes.

</details>

Before working on a **new** feature or issue, update your local `main` branch from `upstream/main`:

```bash
git checkout main
git fetch upstream
git merge upstream/main
```

### 1. Find Something to Work On

- Check the **Issues** tab for open issues: [https://github.com/OWASP/Nest/issues](https://github.com/OWASP/Nest/issues)
- Found a bug or have a feature request? Open a new issue.
- Want to work on an existing issue? Ask the maintainers to assign it to you before submitting a pull request.
- New to the project? Start with issues labeled `good first issue` for an easier onboarding experience.

### 2. Create a Branch

Always create a feature branch for your work:

```bash
git checkout -b feature/my-feature-name
```

### 3. Make Changes and Commit

- Check that your commits include only related and intended changes. Do not include unrelated files.
- If you use AI tools, follow the [AI policy](https://github.com/OWASP/Nest/blob/main/AI_POLICY.md).
- Follow best practices for code style and testing.
- Add tests for any new functionality or changes to ensure proper coverage.
- Run the code quality checks and tests:

  ```bash
  make check-test
  ```

  If you changed the GraphQL schema or frontend GraphQL operations, also run `make graphql-codegen` with Nest application running (see [GraphQL types](#graphql-types)).

- Write meaningful commit messages:

  ```bash
  git commit -m "Add feature: short description"
  ```

### 4. Push Changes

- Push your branch to the repository:

  ```bash
  git push origin feature/my-feature-name
  ```

### 5. Open a Pull Request

- Submit a **Pull Request (PR)** to the `main` branch.
- Your PR will trigger CI/CD pipelines that run automated checks and tests.

### 6. Review and Merge

- Address feedback from maintainers during code review.
- Once approved, your PR will be merged into the main branch.

## Troubleshooting

- **"Unexpected character" error during application execution or Docker image building**
  This error is usually caused by incorrect encoding of `.env` files.

  - Open the `.env` files in a text editor (e.g., VS Code) and save them as "UTF-8 without BOM":
    - Open the `.env` file in Visual Studio Code.
    - Click on the encoding information in the bottom-right corner of the window.
    - Select **"Save with Encoding"**.
    - Choose **"UTF-8"** from the list (ensure it's not **"UTF-8 with BOM"**).
  - Restart the application with `make run` and verify the error is resolved.

## Code of Conduct

Please follow the [Code of Conduct](https://github.com/OWASP/Nest/blob/main/CODE_OF_CONDUCT.md) when interacting with other contributors.

---

Thank you for contributing to Nest! Your contributions help make this project better for everyone.
