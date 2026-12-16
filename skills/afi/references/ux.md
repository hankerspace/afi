# Verify the outcome of a user journey

## Define the task before replaying it

Use the stated need, existing workflows and product rules. Label assumptions about the audience. Write one UX check per scenario.

| Field | Question |
|---|---|
| `basis` | Who is acting, from what state, under what permissions and constraints, and with what data? |
| `target` | What concrete task is the person trying to accomplish? |
| `expect` | Which visible signal and final state would prove success? |
| `steps` | What actions were actually tried, and in what order? |
| `observed` | Where did the task succeed, fail or require avoidable effort? |

Start with primary journeys and expensive mistakes. Continue through every task in each application, including secondary actions, onboarding, return visits, alternate roles and recovery. Cross-check the plan against all entry points. Avoid inventing a human interface for a bare API. For a CLI, check help, invalid arguments, actionable errors, output and recovery.

## Perform and interpret

Start from known synthetic data. Follow the ordinary path without hidden shortcuts. Preserve the sequence of screens or a trace, including failures. Compare what the person could see and choose with what happened internally in requests, application state and storage. Knowing an option exists in the code says little about its discoverability.

| Moment | What to observe | Possible change |
|---|---|---|
| Arrival | Is the purpose clear on first use and in the empty state? | Name the outcome and offer a useful first action |
| Choice | Can the person compare prerequisites, costs and consequences? | Clarify labels and distinguish primary and secondary actions |
| Execution | Are errors near their cause and is progress visible during waits? | Preserve valid input, announce status and prevent duplicate submissions |
| Result | Is the promise fulfilled after the final click and a fresh read? | Show the correct object and state, then offer a relevant next step |
| Recovery | Do back, cancel, network errors and denied permissions leave a way forward? | Restore context, explain how to recover and verify a retry |

A success message can hide a lost write. Reopen or read the object again when it should persist. Simulate failures only in fixtures or controlled environments. Never use a real payment, external send or destructive operation to prove a flow.

## Measure effort carefully

- Count meaningful actions such as selecting, entering data, submitting and going back. Separate automatic waits, measured latency and repeated attempts. Distinguish safeguards such as consent or irreversible-action warnings from unnecessary detours. Preserve comprehension and data protection when reducing steps.
- Interpret labels in context. “OK” can acknowledge routine information. An irreversible decision needs a label that names the action. Respect existing translations, domain vocabulary and required disclosures.
- Separate direct evidence, interpretation and hypotheses. A single session cannot measure satisfaction, conversion or retention. Avoid aggregate scores that mix failures with untested cases.
- Group symptoms by cause. Reference the UI check ID when it explains the friction. Prioritize blockers and misleading behavior. Document out-of-scope pricing, consent or feature choices and their consequences.

## Replay

Repeat the journey with the same starting state, language and acceptance criteria. Verify success, a recoverable error and nearby workflows. Document changes to the test contract before comparing measurements. Test keyboard and assistive technology where relevant and available. Keep failed attempts with their causes. Investigate stale selectors separately and reproduce apparent user-facing failures manually.
