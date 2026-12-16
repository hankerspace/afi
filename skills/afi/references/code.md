# Refactor around observable behavior

## Establish invariants

1. Trace the relevant event, command, route or background job through callers, side effects and data boundaries. Check aliases, indirect exports, string references, dependency injection, generated code and possible external consumers. Edit the source of generated files.
2. Select commands from the project’s lockfile, scripts and CI. Inspect them before execution. Use test services. Record the initial working tree and compare it with the final diff. Preserve concurrent edits.
3. Define observable inputs, outputs, errors, mutations, messages, call ordering and persistence guarantees. Run the closest test first, then the relevant suite. Reproduce existing failures under identical settings.
4. For missing coverage, first write a characterization test against the current implementation. In audit mode, run a temporary external check. Use fixed inputs, a controlled clock and a repeatable seed where relevant. Limit changes to behavior you can verify and record blocked checks.

## Choose a small operation

Start with rules that have to change in several places together, then address risky paths, complex branches and local maintenance costs. In a whole-project run, return to the queue after each batch and finish the other areas even when the main path passes. File length alone is weak evidence for a rewrite.

| Observed problem | Local change | Risk to test |
|---|---|---|
| Two views duplicate a business calculation | Extract the pure rule and parameters, keep formatting local | Units, rounding, time zones, locale |
| One function validates, transforms and writes | Name the transformations and keep effects in the orchestration layer | Write count, order and early returns |
| Deep nesting | Name predicates and add guard clauses | Short-circuiting, cleanup and finally blocks |
| A flag changes the meaning of a call | Split internal paths and keep the public entry point | Missing arguments and defaults |
| Several arguments travel together | Group related invariants in a local type | Nullability, identity and serialization |
| A module depends on hidden internals | Move the calculation closer to its data | Import cycles, lifetime and lazy loading |
| A subclass exists to reuse one service | Extract a collaborator and delegate incrementally | Overrides, method binding and equality |
| A raw response drives the view | Adapt at the boundary and separate presentation state | Missing fields, empty and error states |
| Components mirror derived state | Compute from the authoritative data | Reset behavior, in-progress input and event order |
| Async setup appears in several places | Keep setup, cancellation and cleanup together | Concurrency, timeouts and out-of-order results |
| A read per row | Measure call count, isolate reads and test batching | Sorting, pagination, permissions and transactions |
| Apparently unused code or an empty abstraction | Check extension points before removal or inlining | Reflection, dynamic paths, plugins and compatibility |

Keep similar rules separate if they can evolve independently. Introduce a module only when there is a stable responsibility. When moving a concern across layers, implement it behind the existing contract, redirect one consumer, test it and remove the old path only after accounting for the remaining consumers.

## Verify each change

- State the intended internal difference and the test that would expose a regression. Reread the code immediately before editing. Make a coherent change including callers and tests. Leave unrelated formatting and dependency upgrades alone.
- Run targeted checks. Inspect the diff and new files. When a check fails, reproduce the failure, compare it with the baseline, and fix or undo only your own problematic edits. Investigate flaky tests and inspect snapshot changes before accepting them.
- Match tests to language risks. In JS/TS distinguish missing values, zero and empty strings, and test rejected promises. In Python check iterators, mutability and exceptions. In SQL test NULL, stable order and cardinality. Run the applicable compiler or type checks. In concurrent code, exercise cancellation and reversed response order.
- Preserve exports, HTTP contracts, errors, events, stored data, permissions, transaction boundaries and billing rules. Keep breaking changes and migrations outside a refactoring request unless explicitly authorized. Measure speedups under equivalent conditions before reporting them.

## Example across stages

A cart calculates totals in the list and at checkout. Capture outputs for an empty cart, zero quantity, discounts and cent rounding. Confirm that the server remains the price authority. Extract a shared client calculation only if the rules match. Compare amounts, wire format and call count. Hand long prices and discount rendering to the UI review, then verify the final charge after a quantity change in a sandbox.
