# Evidence journal

The agent investigates the product. The CLI checks stage order, record structure, [whole-project coverage](coverage.md) and evidence integrity. It writes inside the run directory and never edits the product. The report interface is in English. Write findings in English unless requested otherwise.

## Start or resume

From the target root, set `AFI_HOME` to the installed skill directory and choose a private location outside the repository. Adapt shell syntax as needed.

```sh
PROJECT="$PWD"
CLI="$AFI_HOME/scripts/afi.py"
python3 "$CLI" pending --project "$PROJECT"
# If there is no matching unfinished run
RUN="$HOME/.afi/runs/$(date -u +%Y%m%dT%H%M%SZ)-project"
python3 "$CLI" init "$RUN" --project "$PROJECT"
python3 "$CLI" status "$RUN"
```

Add `--mode audit` to `init` for a review without product edits. The default is `improve`. A scope description alone keeps whole-project coverage. Only use `--focused --scope "specific user limit"` when the user explicitly restricts the work. Initialization refuses an existing path. To resume, reuse `RUN`, call `status` and check that the target and test conditions still match. Leave `run.json` (initial Git state when available) and `state.json` (inventory and file hashes) intact. Use one writer per run.

## Record the checks

Complete `code.json`, `ui.json` and `ux.json` in order. Each file has a `basis` string describing the baseline, environment and coverage limits, plus a `checks` object keyed by stable IDs. Use letters, digits, hyphens and underscores. Start each planned case with `target` and `expect`. Fill in the remaining fields after observation. Unfinished cases prevent sealing.

Here is an example of `ui.json`. Substitute actual observations. Reuse IDs across versions when conditions match.

```json
{
  "basis": "Profile form, Chromium 390 × 844, English, light theme. Shared FormActions component.",
  "checks": {
    "profile-mobile-error": {
      "target": "Profile · invalid address · phone",
      "expect": "All actions stay visible at 390 px.",
      "observed": "The message pushed the button off screen. Content width fell from 438 to 390 px.",
      "status": "fixed",
      "source": "src/Profile.css:82",
      "priority": "P1",
      "action": "Allow the message to wrap and test two message lengths.",
      "before": ["evidence/ui-a/02.png"],
      "evidence": ["evidence/ui-b/02.png", "evidence/ui-b/trace.json"]
    }
  }
}
```

| Status | Recording rules |
|---|---|
| `pass` | The test met its expectation. Attach `evidence`. |
| `fixed` | A change was implemented and verified. Include separate `before` and `evidence` files, `source`, `priority` and `action`. Describe the original problem and final result in `observed`. Unavailable in audit mode. |
| `open` | A reproduced problem remains. Supply `evidence`, `source`, `priority` and an `action` with an acceptance criterion. |
| `blocked` | The check could not run or the outcome is uncertain. Use `observed` to describe the attempt, blocker and how to resume. Evidence is optional. |

Use `source` to identify a product location such as `path:line`, symbol, component or screen. It is optional for `pass` and `blocked`. Prioritize data loss or service failure as P0, a blocked primary task as P1, a problem with a workaround as P2 and minor polish as P3.

- Use paths relative to the run directory under `evidence/` with forward slashes. Store regular files locally. URLs and symbolic links are rejected. Supported extensions are `png jpg jpeg webp log txt md json diff`. Open the files and inspect them before sealing. File headers alone do not prove their contents.
- **Code** — in a whole-project run include `files` with the exact paths reviewed in one directory and complete `plan.json` before sealing code. Each evidence list must include a log, text, Markdown or JSON record of the command or procedure, inputs, outcome, real exit status and limitations. Preserve both executions even if their outputs match. Beware of pipelines that hide test failures.
- **UI** — include an actual screenshot in each list. Use separate IDs when states or environments produce different outcomes.
- **UX** — add a sequence such as `"steps": ["Open profile", "Enter an invalid address", "Correct and save", "Reload"]`. Attach step-level observations. Record attempted steps for blocked journeys. A terminal trace can document CLI use.
- If an entire UI or UX phase does not apply and has no planned IDs, replace its file with `{"na":"specific reason"}`. Missing access or tools count as `blocked`. An audit that found no issues still records the checks that passed.

Use the same `source` and `action` text when one fix affects several cases. The report groups matching actions by status and keeps their highest priority. Check counts retain each tested condition.

## Seal and report

Run each command after its corresponding stage.

```sh
python3 "$CLI" seal "$RUN" code
python3 "$CLI" seal "$RUN" ui
python3 "$CLI" seal "$RUN" ux
python3 "$CLI" report "$RUN" --strict
```

`seal` validates the records, including declared blockers. `report` rebuilds `report.html` and `summary.json`. Exit code `2` means invalid input or a command error. With `--strict`, code `1` means that open or blocked checks remain and the report is available. Code `0` indicates command success. Always review the exclusions and coverage.

To revise sealed findings, use a command such as `python3 "$CLI" reopen "$RUN" ui`. This removes generated reports and reopens UI and UX while preserving drafts and evidence. Rerun affected checks and seal each phase again. Changes to the product itself do not alter archived evidence hashes.
