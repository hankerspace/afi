# Whole-project coverage and recovery

## Start with the repository

Set `PROJECT` to the requested project root. For a Git work tree, AFI expands a subdirectory to the top level unless the user requested a focused review. Confirm the printed root before editing. Include sibling workspaces, services, libraries, apps, background workers, scripts, tests, data migrations, configuration and docs. In a workspace containing separate repositories, start from the common project folder. Use a single private, persistent run directory per review.

```sh
CLI="$AFI_HOME/scripts/afi.py"
python3 "$CLI" pending --project "$PROJECT"
# Only for a new mission
RUN="$HOME/.afi/runs/$(date -u +%Y%m%dT%H%M%SZ)-project"
python3 "$CLI" init "$RUN" --project "$PROJECT"
python3 "$CLI" status "$RUN" --all
```

`pending` searches `~/.afi/runs` for unfinished whole-project runs with the same root, including reports with unresolved blockers. Use `--runs-dir` for another location. Compare the user’s goal, mode, commit and current diff before resuming. Never resume an improvement task as an audit or mix separate requests. Preserve useful completed work and recheck any stale evidence. For a blocked report, reopen the first affected phase once the missing prerequisite is available.

The local `state.json` contains the initial list of paths under `inventory.files`. AFI lists tracked and non-ignored untracked paths in Git, including initialized submodules, or walks the directory tree outside Git. It skips common untracked dependency, metadata and cache folders such as `node_modules` and `.venv`. Symbolic links are entries, never directories to follow. Check ignore rules, workspace manifests and submodule availability for missing first-party areas. If an owned area cannot be inspected, record it as a blocker against its manifest or owning directory. Document exclusions in `basis`. Never read credentials into the journal.

## Code queue and UI/UX plan

- Review every path. Inspect executable logic, contracts and failure paths. Inspect configuration, infrastructure and tests for their effect on the product. For generated assets or binaries, verify provenance, references and the owning build or runtime behavior. Record a blocker if verification is unavailable. Leave healthy files unchanged.
- Add a `files` list to every code check. List exact project-relative paths with forward slashes. Group only related files in the same direct directory and only when the observation and evidence cover all of them. Use separate checks for independent behavior even in a flat project. No globs or directory shortcuts.
- As you review each directory, fill in both decisions in `plan.json`. Each value is a nonempty array of unique check IDs or an object with a specific `na` reason. Assign a journey or screen to one owner. For supporting directories, explain which owner covers the surface. Keep IDs stable. Record the route or task, role, state and environment behind each ID in the corresponding stage draft.
- Cross-check the inventory against route declarations, navigation, feature flags, commands, role permissions, application entry points and integrations. Plan every user-facing surface and task, including settings, administration, errors, empty states, recovery and alternate entry points. Add a check per relevant state and environment. Do not sample one screen or feature as a stand-in for others. A missing test account, tool or environment is a planned `blocked` case.
- A non-graphical API may have no UI. A CLI can have UX without UI. Justify applicability independently in every directory. An entire UI or UX phase can use `{"na":"specific reason"}` only if no check IDs were planned for that phase.

A small example of `plan.json` follows. Adapt every entry to the inventory.

```json
{
  ".": {
    "ui": {"na": "Build configuration only. Screens live in app."},
    "ux": {"na": "No human entry point in the root."}
  },
  "api": {
    "ui": {"na": "JSON endpoints only."},
    "ux": {"na": "Search behavior is exercised by app/search-retry."}
  },
  "app": {
    "ui": ["search-wide", "search-narrow", "empty-wide", "empty-narrow"],
    "ux": ["search-success", "search-retry"]
  }
}
```

## Save each batch and move on

Set the phase’s `basis` in its JSON file. Edit the existing `checks` object incrementally or append new checks atomically with `record`. The batch is a flat mapping of new IDs to completed checks, without a `checks` wrapper. Example for `api-batch.json` after collecting the real log.

```json
{
  "search-api": {
    "files": ["api/query.py", "api/test_query.py"],
    "target": "Search input handling",
    "expect": "Whitespace and mixed case produce the same results.",
    "observed": "The input normalization and ordering tests passed.",
    "status": "pass",
    "evidence": ["evidence/query-tests.log"]
  }
}
```

```sh
python3 "$CLI" record "$RUN" code "$RUN/api-batch.json"
python3 "$CLI" status "$RUN"
```

`record` rejects duplicates instead of overwriting earlier work. Revise an existing check in its phase file. The default queue preview shows up to eight entries at once. Continue until the queue is empty, then seal and move immediately to the next phase. Sealing code freezes the UI and UX plan. Every planned ID must correspond to an actual check. UI and UX checks use the standard [journal fields](journal.md) without `files`.

## Changes and interruptions

- For added paths, `sync` extends the inventory and plan, reopens the review and keeps all drafts and evidence. Original paths remain obligations after deletion or rename. Verify the removal and its callers. For a new screen or journey discovered later, `reopen "$RUN" code` and extend the plan. Retain the original cases.
- A changed file at the same path does not change the path inventory. Compare the current diff with the prior checkpoint. Recheck changed behavior and all affected consumers. Evidence checksums protect saved records, not the live application.
- On interruption, preserve the current phase, last verified ID, pending work, blockers, test setup and next action in `$RUN/resume.md`. On resume, run `status` and reconcile those notes with actual files. Continue automatically through the remaining stages while the session is active.
- `report --strict` refuses an unsealed phase or an incomplete inventory. Blocked work can be recorded so independent work can continue, but the result stays partial. Open findings count as reviewed and keep the result unresolved. A focused review is labelled separately and cannot be reported as a whole-project review.
