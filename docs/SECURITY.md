# Security and quality gates

This project uses read-only, non-deploying CI. An exchange account and repository
secrets are not needed to run the quality checks. Passing them says nothing about
future trading performance.

| Check | What it verifies | Important limit |
|---|---|---|
| `paper-trading-ci` | Unit/integration tests on Python 3.11–3.13; build and install wheel outside checkout; verify Docker build + simulated ledger offline | A passing replay is not a live-exchange or profit test. |
| Gitleaks community CLI | Detect known secret patterns across fetched Git history; report with values redacted | Not pre-push blocking. A clean report does not prove a repo never held a secret. |
| actionlint | Validate syntax, contexts and jobs of all Actions workflows; integrates shellcheck when installed | A static check is not a GitHub-hosted run. |
| Ruff and Bandit | Ruff syntax/Pyflakes correctness on source and tests; gate on medium-or-higher severity & confidence Bandit findings in production Python | Human review and behavior tests remain necessary. |
| pip-audit | Resolve the current project's build, runtime and optional dependencies; check exact direct/transitive pins against public package advisories | Snapshots one Linux/Python environment per run; no advisory does not mean risk-free. |
| Dependabot | Weekly GitHub Actions, pip and Docker update pull requests, with bounded PR counts | Repository alerts/security updates and dependency graph are separate settings. No automatic merges. |

The `security-quality` workflow runs on PRs to and pushes to `main`, weekly,
and on manual dispatch. Jobs time out and older superseded builds are canceled.
These jobs consume the repository's available GitHub Actions minutes and artifact
storage; they do not enable a paid feature. On successful dependency resolution,
the exact package list and CycloneDX JSON are retained in a GitHub artifact for
seven days. Artifacts must never contain credentials or runtime account data.
No dependency scanning service is sent source code: pip/pip-audit request
public package metadata and advisories; Gitleaks, actionlint, Ruff and Bandit
analyze the checkout on the runner.

## Settings the repository owner can verify

These are administrative settings rather than changes applied by this file.
In **Settings → Advanced Security / Code security**, turn on available free
Dependency graph, Dependabot alerts and Dependabot security updates. Confirm
that version updates are active after the config reaches the default branch.
Leave Actions permissions at `contents: read` by default, with Actions unable
to approve pull requests; keep token-write permissions off for fork PRs.

If the account's *existing* plan supports it, protect `main`, disallow force
push/deletion and require successful test/quality jobs plus resolution of
conversations. Confirm actual check names from a completed run first. On
a private personal repo GitHub Free may not include protected branches or
rulesets. Do **not** change repository visibility, opt into a paid trial, or
buy GitHub Secret Protection / Code Security to make a badge appear. The CLI
scans above do not imply native CodeQL, secret push protection or dependency
review are enabled.

## Reproduce and triage

Run the commands in [.github/workflows/security.yml](../.github/workflows/security.yml)
on a clean clone for exact tool versions, binary checksums and audit flags.
If an advisory is reported, inspect the pinned package and upstream fix; update
dependencies in a separate PR and rerun. If the advisory service is unreachable,
the dependency audit must **fail**, not silently skip a package. Apply the same
rule to scanner/checksum verification. Never paste a real credential into a
test or failure discussion.

References: [GitHub security settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-security-and-analysis-settings-for-your-repository),
[GitHub ruleset availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets),
[advanced security billing](https://docs.github.com/en/billing/concepts/product-billing/github-advanced-security),
[Dependabot configuration](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates/configuring-dependabot-version-updates),
[Gitleaks](https://github.com/gitleaks/gitleaks), [actionlint](https://github.com/rhysd/actionlint),
[Ruff](https://docs.astral.sh/ruff/), [Bandit](https://bandit.readthedocs.io/),
[pip-audit](https://github.com/pypa/pip-audit).
