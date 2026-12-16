# Review the rendered UI

## Establish the baseline

Inspect the project’s design documentation, component library, tokens, examples, visual tests and mature flows. Record the relevant location and the strength of the rule.

- **Documented** — an applicable, testable requirement. If specifications conflict, identify the version and component actually in use.
- **Inferred** — several independent screens share a convention. Inspect wrappers and approved variants. Exclude the screen under review from the reference group.
- **Unknown** — evaluate readability and task completion. A common font, standard component or aesthetic preference alone is insufficient evidence of a defect.

A recurring accessibility defect still warrants a fix. Preserve brand identity unless a redesign is in scope.

## Plan coverage before editing

Reconcile the UI plan with navigation, routing, roles and shared components across every app. Include alternate entry points, menus, dialogs and transient states. Add missing cases to the plan before proceeding. Document environment limits and explicit exclusions in `basis`.

| Surface | Cases to check | Evidence to keep |
|---|---|---|
| Responsive web | Normal and narrow widths, both sides of breakpoints, keyboard, zoom and long text | Actual CSS dimensions, browser, settings, viewport and full-page captures if useful |
| Desktop | Minimum and large windows, scaling, theme, shortcuts and overlays | Platform, size, pixel density and whole window |
| Native mobile | Small and large screens, supported rotations, text size, soft keyboard and safe areas | Device or simulator, OS, scale and gesture |
| Shared component | Supported variants plus at least one integrated screen | Props, state, host screen and baseline rule |

For every screen, cover supported environments and applicable initial, loading, content, empty, error, permission and success states. Reuse shared setup, then check each screen in context. Record unreachable combinations as blocked. Stay within supported platforms and themes.

## Observe and measure

1. Start an isolated test session. Record data, theme, locale, relevant time and entry path. Wait for a stable visible condition. Check whether a mock, blocked font or forced state caused the apparent problem.
2. Review at actual size. Reveal deferred content on long pages. Compare the viewport and full-page captures to distinguish capture artifacts from sticky element defects. Capture active errors, focus and menus. Check for content hidden under the keyboard, drawers and headers.
3. Support findings with measurements or reproducible behavior. Check boxes, spacing, wrapping, overflow, target sizes and contrast on the real background. Distinguish intentional scrolling within a list from page overflow. Inspect reading order, headings, accessible names, text alternatives, keyboard use, focus visibility and restoration, reduced motion and status announcements. Automated checks provide only part of the evidence.
4. Connect observations to causes. Record whether the issue violates a rule, appears at a boundary, differs between states or represents an optional improvement. Separate observed impact from inferred intent. Reproduce intermittent defects and report the observed frequency.
5. Fix the responsible element using existing components and tokens. Review other consumers before changing a shared primitive. Avoid hiding clipped content, removing useful guidance or inventing new business states.

## Verify the change

Compare before and after with identical data, fonts, zoom, platform and settings. Test the failing case and a healthy reference case. Save separate, real screenshots. In audit mode leave the issue `open` and describe the remedy. Clearly label any mockup as a proposal. Avoid sensitive screenshots, including unrelated tabs and notifications. Carry the implications for decisions, interaction and recovery into the UX review.
