# Reproducible browser captures

Use this optional driver for local test servers when an isolated browser context fits the product. Prefer the project’s authorized tooling for native clients and existing authenticated sessions. The driver accepts HTTP(S) on `localhost`, `127.0.0.1` and `[::1]`. It launches a fresh Chromium context, disables service workers and blocks cross-origin requests through Playwright routing. Inspect the counters in `trace.json` before blaming a missing resource on the application. A local server can still reach live services. Use test data and a test configuration.

## Prepare a browser

Use Node 20 or newer with Playwright, plus axe-core when `axe` is enabled. Dependencies resolve from the script or the trusted installation specified by `AFI_BROWSER_HOME`. Keep them separate from the target project. The full AFI repository includes a lockfile. For a standalone skill installation, the equivalent optional setup is below.

```sh
export AFI_BROWSER_HOME="$HOME/.afi/browser"
npm install --prefix "$AFI_BROWSER_HOME" --ignore-scripts --no-save playwright@1.66.0 axe-core@4.14.1
"$AFI_BROWSER_HOME/node_modules/.bin/playwright" install chromium
```

If Chrome is already installed, set `AFI_CHROME=1` in the environment to use it instead of downloading Chromium. Screenshots and measurements from the project’s own browser tools also work with the journal.

## Describe the scenario

Create a JSON file in the run directory. Verify the selectors and actions against the real page. Keep secrets out of the scenario. Adapt this local search example to the product.

```json
{
  "url": "http://127.0.0.1:3000/",
  "width": 390, "height": 844, "mobile": true,
  "theme": "light", "locale": "en-US", "motion": "reduce", "axe": true,
  "steps": [
    {"op": "visible", "selector": "main"},
    {"op": "shot"},
    {"op": "fill", "selector": "input[type=search]", "value": "apricot"},
    {"op": "press", "key": "Enter"},
    {"op": "exact", "selector": "[role=status]", "value": "1 result"},
    {"op": "count", "selector": "main ul li", "value": 1},
    {"op": "shot"}
  ]
}
```

```sh
node "$AFI_HOME/scripts/capture.mjs" "$RUN/search.json" "$RUN/evidence/search-a"
```

- Desktop defaults are 1440 × 900, `mobile: false`, `light`, `en-US`, `no-preference` motion and `axe: false`. Set dimensions, theme (`dark`) and motion (`reduce`) for the planned coverage. Mobile mode enables touch and viewport handling at device scale factor 1. This is browser emulation.
- `click`, `hover`, `focus`, `visible` and `hidden` take a Playwright `selector`. Use an additional `value` for `fill`, `select` and `text`. The latter checks a case-sensitive visible substring. `press` takes a `key` such as `Tab`. `reload` refreshes the page. `shot` captures the viewport and `full` captures the page. Include at least one capture and at most 100 steps.
- `exact` checks the full visible text after trimming outer whitespace. For a list, first wait for a loaded state, then use `count` with a nonnegative integer `value`. This immediate assertion counts every matching element. Add `:visible` to the selector to exclude hidden elements. Check both the count and the content to catch extra results.
- Choose a fresh output directory. Capture names match the step number, such as `02.png`. Inspect screenshots and `trace.json`. On overflowing mobile pages, `viewport` (window inner dimensions) can expand. Compare `contentWidth` with `layoutViewport` (root client dimensions) and the configured width. Focus, heading levels and axe findings need interpretation. The trace omits selectors and input values, but screenshots can contain displayed data.
- A failed step stops the scenario with a nonzero exit code. Inspect the trace and `failure.png` when available. Completion only confirms the explicit actions and assertions. Evaluate the user outcome, coverage and accessibility signals before assigning a status. Preserve earlier attempts and use a new directory for the second capture.
