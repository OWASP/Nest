# Maintenance

This section documents maintenance procedures for OWASP Nest, including dependency
updates, vulnerability scanning, and security.txt renewal.

## Dependency maintenance

Nest keeps dependencies current through Dependabot version updates and
security-driven fixes when audits or scans find actionable vulnerabilities.
Prefer fixes that have an available patched release.

Configuration lives in [`.github/dependabot.yml`](https://github.com/OWASP/Nest/blob/main/.github/dependabot.yml).

### Dependabot version updates

Dependabot opens weekly, grouped version-update PRs on `main` each Thursday for:

- docker
- docker-compose
- github-actions
- pnpm (Dependabot ecosystem `npm`)
- poetry (Dependabot ecosystem `pip`)
- pre-commit
- terraform

Each ecosystem uses a 21-day cooldown so routine bumps wait for mature releases.
Review the PR, ensure CI is green, then merge.

Docker updates ignore major bumps for `node`, and major/minor bumps for
`python`, as configured in Dependabot.

### Detect vulnerabilities

For dependency findings, run:

```bash
make security-dependency-scan
```

That target runs package-manager audits (`pip-audit` for Poetry projects,
`pnpm audit` for pnpm workspaces), then CVE Lite CLI, OSV, and a Trivy
filesystem vulnerability scan. For misconfigurations and secrets in the
repository (blocking in CI):

```bash
make security-repository-scan
```

When the finding is in a container image (OS packages, installed deps under
`.venv` / `node_modules`, and Node/npm-bundled packages), also run:

```bash
make security-image-scan
```

All three Trivy scans use [`.trivy.yaml`](https://github.com/OWASP/Nest/blob/main/.trivy.yaml)
(MEDIUM, HIGH, CRITICAL, and UNKNOWN severities) but run different scanners:
the dependency scan runs `vuln` only, the repository scan runs `misconfig` and
`secret`, and the image scan runs all three. `.venv` / `node_modules` are not
skipped so image scans inventory installed packages.

Also watch Dependabot pull requests and GitHub dependency alerts.

### Unfixed findings

A vulnerability with no patched release yet is handled differently depending
on where it is found.

**Dependency findings are advisory.** `make security-dependency-scan` exits
non-zero on any finding, but in CI the dependency audit and dependency check
jobs run with `continue-on-error: true`, so they never block a merge. If no
fixed version exists, leave the finding in place and fix it once a patched
release is available. Do not open a PR only to track it. The exception is an
accepted `pnpm audit` finding: its suppression must still be committed (see
below).

**Image findings block releases.** `make security-image-scan` fails on any
finding at the severities above, and that includes unfixed vulnerabilities
because `.trivy.yaml` does not set `ignore-unfixed`. CI/CD runs the same target
against the release images, and image signing, infrastructure bootstrap, and
deployment all wait for it, so one failing finding stops the release.

To accept an image finding you cannot fix, add it to the matching section
(`vulnerabilities`, `misconfigurations`, or `secrets`) of
[`.trivyignore.yaml`](https://github.com/OWASP/Nest/blob/main/.trivyignore.yaml).
Scope the entry as narrowly as possible: `vulnerabilities` entries may use
`paths` or `purls`, while `secrets` and `misconfigurations` entries must use
`paths` (Trivy matches `purls` only for vulnerabilities). Explain in
`statement` why the risk is acceptable, and re-run `make security-image-scan`.
The repository scan reads the same ignore file, so a loose entry weakens both
scans. Because Trivy lists suppressed findings in its output, check that only
the intended finding is suppressed and that unrelated matches still fail.
Remove the entry once a fixed version ships.

A failed release scan cannot be fixed in place. Image build has already pushed
the release tags to ECR, and the release repositories use immutable tags. The
failed run also scans with the `.trivyignore.yaml` from its own commit, so
re-running it does not pick up a later exception. Merge the fix or exception to
`main`, then publish a new release under a new tag. Staging deploys nightly or
on manual dispatch, and its tags include the date and commit SHA, so the next
staging run after the fix is merged builds new images.

Accepted unfixed `pnpm audit` findings must be committed manually in the
owning workspace’s `pnpm-workspace.yaml` under `audit.ignore` (preferred) or
legacy `auditConfig.ignoreGhsas`. Do not use `pnpm audit --ignore-unfixable`
in Nest targets — it rewrites workspace config during checks.

### Security updates

When a finding needs a fix sooner than cooldown or age gates allow, update
dependencies manually (or merge a Dependabot security PR) using the path for
that ecosystem.

#### pnpm

pnpm workspaces enforce a 21-day `minimumReleaseAge` in each
`pnpm-workspace.yaml` (root, `frontend/`, `e2e/`, `cspell/`). Edit the workspace
that owns the vulnerable package (and its lockfile).

**Project and transitive packages:** bump the direct dependency when possible,
or pin the patched version with `overrides` in that workspace’s
`pnpm-workspace.yaml`. If the release is younger than 21 days, also add the
exact `package@version` to `minimumReleaseAgeExclude` (security pins usually
need both). Refresh the lockfile, then re-run `make security-dependency-scan`.

**Node/npm-bundled packages:** vulnerabilities inside the Node image’s bundled
npm tree (under `/usr/local/lib/node_modules/npm/...`) are **not** fixed with
pnpm overrides. Patch them in the Dockerfile by packing the fixed package and
replacing the bundled copy, with CVE comments — see
[`docker/frontend/Dockerfile`](https://github.com/OWASP/Nest/blob/main/docker/frontend/Dockerfile).
Validate with `make security-image-scan`.

#### poetry

Poetry enforces `min-release-age = 21` in
[`backend/poetry.toml`](https://github.com/OWASP/Nest/blob/main/backend/poetry.toml),
[`docs/poetry.toml`](https://github.com/OWASP/Nest/blob/main/docs/poetry.toml),
and
[`infrastructure/poetry.toml`](https://github.com/OWASP/Nest/blob/main/infrastructure/poetry.toml).
Bump the package and refresh the lockfile. If the release is newer than 21 days,
add the package **name** (not `name@version`) to `min-release-age-exclude` in
the matching `poetry.toml`. Dependabot covers `backend`, `docs`, and
`infrastructure` Poetry updates.

#### Other ecosystems

For github-actions, pre-commit, docker, docker-compose, and terraform, prefer
Dependabot PRs. When a security fix cannot wait, bump the pin or image tag
manually in the same files Dependabot would change.

### Verify

After applying a fix:

1. Re-run the Detect commands above (`make security-dependency-scan`, and
   `make security-image-scan` when relevant).
2. Confirm CI **Dependency vulnerability audit** and **Dependency vulnerability check** jobs no
   longer report the finding.
3. Once a release is older than 21 days and the lockfile still resolves without
   them, remove obsolete `minimumReleaseAgeExclude` /
   `min-release-age-exclude` entries.

## security.txt renewal

Nest publishes RFC 9116 disclosure metadata at
[`frontend/public/.well-known/security.txt`](https://github.com/OWASP/Nest/blob/main/frontend/public/.well-known/security.txt)
and an OpenPGP public key at
[`frontend/public/.well-known/pgp-key.txt`](https://github.com/OWASP/Nest/blob/main/frontend/public/.well-known/pgp-key.txt).

Renew when `Expires` is within about 30 days (tools tests warn) or when rotating
the Nest security mailbox key. GnuPG runs inside
`docker/tools/Dockerfile.security` — no host `gpg` install is required.

### Renew

Provide a PGP passphrase via `NEST_SECURITY_PGP_PASSPHRASE` (avoid putting
passphrases on the CLI / shell history):

```bash
export NEST_SECURITY_PGP_PASSPHRASE='...'
make tools-renew-security-txt
```

Pass extra flags with `RENEW_SECURITY_TXT_ARGS`:

```bash
make tools-renew-security-txt \
  RENEW_SECURITY_TXT_ARGS='--expires 2028-07-01T00:00:00-07:00'
```

That builds/runs the Nest security image, which executes
[`tools/security/renew_security_txt.py`](https://github.com/OWASP/Nest/blob/main/tools/security/renew_security_txt.py)
and:

1. Generates a passphrase-protected Ed25519 OpenPGP key for
   `OWASP Nest Security <nest+security@owasp.org>` whose GnuPG expiry matches
   `security.txt` `Expires`
2. Clearsigns `security.txt` with that key (RFC 9116 §2.3). Any existing
   clearsign wrapper is stripped first so the file is never double-signed.
3. Writes the public key to `frontend/public/.well-known/pgp-key.txt`
4. Writes the clearsigned `frontend/public/.well-known/security.txt`
5. Exports the private key to `tools/security/private/`

### After renewing

1. Store the private key **and passphrase** in the organization secret store used
   for Nest security mail, then delete the local export under
   `tools/security/private/`.
2. Never commit private key material or passphrases.
3. Open a PR with the updated `security.txt` and `pgp-key.txt`.
4. After deploy, confirm
   `https://nest.owasp.org/.well-known/security.txt` and
   `https://nest.owasp.org/.well-known/pgp-key.txt` resolve. Playwright e2e
   also covers serving these paths against the Nest frontend (`WellKnown.spec.ts`).
5. Run `make test-tools` (or `make check-test-tools`) so the security.txt checks
   stay green.
