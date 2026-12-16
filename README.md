# AFI — Auto Fullstack Improver

[![Publish AFI](https://github.com/hankerspace/afi/actions/workflows/release.yml/badge.svg)](https://github.com/hankerspace/afi/actions/workflows/release.yml)
[![Release](https://img.shields.io/github/v/release/hankerspace/afi)](https://github.com/hankerspace/afi/releases/latest)

AFI is a Codex skill for improving an existing application. It follows one user goal through three stages, preserves the evidence for each change and produces a local HTML report and a JSON summary.

| Stage | What Codex does | How it checks the result |
|---|---|---|
| 1 · Refactor code | Simplifies logic and dependencies while preserving public behavior | Runs characterization tests before and after each change |
| 2 · Review the UI | Checks the rendered layout, design conventions, responsive states and accessibility | Compares screenshots, focus behavior and measurements under matching conditions |
| 3 · Improve UX | Removes obstacles in the main journey and its recovery paths | Replays the task and checks the actual outcome, including persisted state when relevant |

## Install for Codex

Run this command to install AFI for your user account from the default branch. It requires Node.js and npm. The evidence journal uses Python 3.10 or later with no third-party Python packages.

```sh
npx --yes skills@1.11.0 add hankerspace/afi --skill afi --agent codex --global --yes
```

For a project-only installation, run the command in the target repository with `--project` in place of `--global`. Choose one installation method to avoid duplicate skill entries.

Open a new Codex session in the project you want to improve. Try one of these prompts.

**Apply and verify improvements**

> $afi Improve signup from the API to the confirmation screen. Keep the API contract stable. Check desktop and mobile layouts, then test successful signup and recovery from an invalid email using test data.

**Audit without product edits**

> $afi Audit search without editing the product. Check loading, empty results and recovery from a typo. Rank findings by impact and include evidence.

## Install in GitHub Actions

Use the versioned action in another repository to install AFI on a runner. The action requires Python 3.10+ on `PATH`. It installs the skill files, exposes `path` and `version` outputs, and sets `AFI_HOME` for later steps in the same job. Running Codex or reviewing a product is a separate step that you control.

```yaml
name: Install AFI
on: workflow_dispatch
permissions:
  contents: read

jobs:
  install:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.13"
      - uses: hankerspace/afi@v1.1.0
        id: afi
      - name: Verify the installed skill
        run: |
          test -f "$AFI_HOME/SKILL.md"
          python "$AFI_HOME/scripts/afi.py" --version
```

The default destination is `$CODEX_HOME/skills/afi` or `~/.codex/skills/afi`. Set the optional `skills-dir` input to a different **parent** directory. Identical installations are safe to repeat. The action leaves a conflicting installation intact and fails with an explanation. On ephemeral runners, add the action to each job that needs the skill.

## Install a specific release without npm

Download the two ZIP files and `SHA256SUMS` from [GitHub Releases](https://github.com/hankerspace/afi/releases/latest). In an empty directory containing those files, verify the checksums, unpack the project and run its installer.

```sh
shasum -a 256 -c SHA256SUMS
unzip afi-project-1.1.0.zip
python3 AFI/tools/release.py install
```

Use `sha256sum -c SHA256SUMS` on Linux. For a custom skills directory, append `--dest /path/to/skills`. If you already manage the skills directory yourself, the smaller `afi-1.1.0.zip` contains just the installable `afi/` folder. Back up any existing custom installation outside your skills directory before changing versions.

## What a run produces

Codex reads the project, makes the requested edits and interprets the results. The [evidence journal](skills/afi/references/journal.md) checks phase order, required evidence and file hashes. Audit mode instructs the agent to leave the product untouched and rejects claims of applied fixes in the journal. It does not enforce filesystem permissions.

Each full run has a private directory outside the product.

- `report.html` groups related fixes, compares before and after captures and filters checks by status.
- `summary.json` contains the structured findings, priorities, actions and per-stage results.
- `evidence/` holds local test logs, screenshots and traces. Keep these files beside the report so its links work.

Use synthetic data and review screenshots before sharing them. An inaccessible screen stays blocked. A stage can be marked inapplicable with a reason, for example when a CLI has no graphical interface. The report covers the recorded checks only.

The `report --strict` command exits with `0` when all applicable checks pass or have verified fixes, `1` when checks remain open or blocked, and `2` for a validation or command error.

## Optional browser automation

AFI can use the project’s existing browser or simulator. For reproducible local web scenarios, the [capture driver](skills/afi/references/capture.md) uses Playwright and optionally axe-core. From the AFI repository, run the following with Node.js 20 or later.

```sh
npm ci --ignore-scripts
./node_modules/.bin/playwright install chromium
export AFI_BROWSER_HOME="$PWD"
```

If Google Chrome is installed, you can set `export AFI_CHROME=1` in place of the Chromium download. Make these environment variables available to the session that runs the driver. Use a local test server with isolated data. Cross-origin requests can be blocked during capture, so check the trace before attributing failures to the product.

## Test and release

With the browser prepared, run the same checks locally.

```sh
python3 -m unittest discover -s tests -v
npm test
python3 tools/release.py build
(cd dist && shasum -a 256 -c SHA256SUMS)
```

[Tests](.github/workflows/test.yml) run on pull requests and branch pushes. The [publication workflow](.github/workflows/release.yml) runs the same tests on `main`, including an installation through the local action. Only a successful run on the current head of `main` can publish a new version. The job creates the Git tag and GitHub Release, uploads both ZIPs and their checksums, then verifies a fresh download. It leaves published versions unchanged.

For the next release, run `npm version patch --no-git-tag-version`, set `VERSION` in `skills/afi/scripts/afi.py` to the same value and update the versioned examples in this README. Merge into `main`. You can also run **Publish AFI** manually on `main`. The workflow uses the repository’s built-in token. It needs no personal access token or npm publishing credentials.
