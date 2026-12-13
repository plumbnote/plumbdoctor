# PlumbDoctor UI/UX audit

An audit of the PlumbDoctor desktop app as of the feature-parity branch (`feat/plumbcheck-parity`,
9179091), and of the redesign on the shared Plumbnote design system
(`design/plumbnote-design-system`, `plumbnote-common` 0.2.0). It follows the PlumbCenter
redesign and the PlumbDoctor steps in `plumbnote-common/docs/ROLLOUT.md`.

## Method

- Every screen was rendered by the real app (PySide6, Windows 11, the real platform plugin and
  fonts), not mocked. [`scripts/capture_screens.py`](../scripts/capture_screens.py) builds
  `MainWindow` with temporary settings and the update check off. It opens the bundled n8n
  example with its baseline and regression runs, simulates the mapping, and saves each page with
  `QWidget.grab()`.
- Each page was captured in dark and light at 1280x800 and 900x600. Both sets have the empty Trace page,
  the `?` guide and the command palette. The after set adds the guide's highlight and the inline
  error a broken file now gives.
- The same script ran on the old and the new code. The screen was at 150% scale, so the images are
  1.5 times the window size.
- Not audited: native file dialogs, the Ask AI consent dialog (a native message box), and a live
  AI answer, because no real provider is called.

## Findings before the redesign, and what changed

| # | Finding (before) | Severity | Change (after) |
|---|---|---|---|
| 1 | The current page fills its whole nav button with the bright accent, so the sidebar shouts. There is no app name or icon. | High | The sidebar has the brand, Lucide icons and quiet nav items. The current one has a soft accent tint. The accent marks only the next action (Open trace…, Simulate mapping, Next in the guide), the current place and focus. |
| 2 | The Trace page is empty panes and a one-line hint before a file is opened. Evidence and Repair show "(none)" boxes and empty tables. | High | Each page has an empty state (icon, title, one line of help, one action): "No trace open", with Open example or Go to Trace. |
| 3 | A file that cannot be opened (trace, baseline, regression runs, report export) raises a modal message box that hides the work. | High | An inline danger banner names the file and the reason, offers "Choose another file" where it helps, and stays until the next good file. Its text is plain text, so a file name or error cannot inject markup. |
| 4 | The diagnosis sentence sits as plain text at the bottom of the Trace page. | Medium | It is a banner under the page header: red for a broken handoff, green when every handoff is fine, amber when there are warnings. |
| 5 | No page titles. Section headings are small uppercase labels. Long sentences double as headings ("Candidate mappings (inferred, ranked): select one, then simulate it on Repair"). | Medium | Each page has a title and one line of help. Sections are panels with a short heading and a muted hint, in the shared type scale (Inter 13/15/18). |
| 6 | Status is coloured text: green "ok", red "FAILED", green/amber finding lines, a bordered Pass/Fail badge. | Medium | Step status and the repair result are shared badges (soft tint, no border). Findings are soft green (confirmed) or amber (inferred) blocks with primary-colour text, which passes WCAG AA in both themes. |
| 7 | JSON inputs, the repaired run and input values use the proportional UI font. | Medium | They use JetBrains Mono on the code background. |
| 8 | The full file path (often 120+ characters) wraps across the toolbar. | Medium | The file name and format are shown. The full path is in the tooltip. |
| 9 | Fonts depend on the machine, and the stylesheet's `"Segoe UI", sans-serif` list makes Qt scan every installed font at start-up. | Medium | Bundled Inter and JetBrains Mono (OFL), and one family per rule. A test rejects a fallback list. See [PERFORMANCE_AUDIT.md](PERFORMANCE_AUDIT.md). |
| 10 | Theme is a "Light mode"/"Dark mode" button. A shared `"system"` theme from PlumbCenter was followed only once, at the moment it arrived. | Medium | A segmented Dark / Light / System control. System follows the OS live (`watch_system_theme`). The local setting stores "system" too. |
| 11 | Tables show row numbers and grid lines, and their headers are lower case ("source", "why"). | Low | No row numbers or grid, sentence-case headers, shared table style. |
| 12 | Asking the AI shows only a text line while it waits. | Low | A spinner sits next to the Ask AI button while it waits, and stops when the answer arrives or the user stops waiting. |
| 13 | The `?` guide has a hard-coded sky outline, an inline 15 px title and a text "CLI:" line. | Low | It uses the theme's accent for the outline, the shared title and mono styles, a ghost Back and a primary Next. |
| 14 | Keyboard focus: the old sheet drew a 2 px accent ring. The shared sheet does not draw one on primary buttons. | Low | PlumbDoctor adds a visible ring on every button. The shared sheet should get the same fix; noted in the PR. |
| 15 | The accent was the brand sky, the same as PlumbCenter's, while PlumbDoctor's tile in PlumbCenter is emerald. | Decision | Emerald, the tile colour: `#34d399` dark, `#047857` light. Both reach 4.5:1 on every surface they are used on, and a test checks this. It is one constant in `plumbdoctor/gui/theme.py`, so the founder can change it. |

## Before and after

| | Before | After |
|---|---|---|
| Trace, dark, 1280x800 | ![](design/before/trace-dark-1280x800.png) | ![](design/after/trace-dark-1280x800.png) |
| Trace, light, 900x600 | ![](design/before/trace-light-900x600.png) | ![](design/after/trace-light-900x600.png) |
| Evidence, light, 1280x800 | ![](design/before/evidence-light-1280x800.png) | ![](design/after/evidence-light-1280x800.png) |
| Evidence, dark, 900x600 | ![](design/before/evidence-dark-900x600.png) | ![](design/after/evidence-dark-900x600.png) |
| Repair, dark, 1280x800 | ![](design/before/repair-dark-1280x800.png) | ![](design/after/repair-dark-1280x800.png) |
| Repair, light, 1280x800 | ![](design/before/repair-light-1280x800.png) | ![](design/after/repair-light-1280x800.png) |
| Empty Trace page | ![](design/before/empty-trace-light-1280x800.png) | ![](design/after/empty-trace-light-1280x800.png) |
| A file that cannot be opened | a modal message box (not captured) | ![](design/after/error-trace-light-1280x800.png) |
| The `?` guide | ![](design/before/guide-dark.png) | ![](design/after/guide-dark.png) |
| Guide highlight | | ![](design/after/guide-highlight-dark-1280x800.png) |
| Command palette | ![](design/before/palette-light.png) | ![](design/after/palette-light.png) |

Every page in both themes and both sizes is in [`design/before`](design/before) and
[`design/after`](design/after).

## What it is built from

`plumbdoctor/gui/theme.py` keeps the names the rest of the app used (`build_stylesheet`,
`concrete_theme`, `system_theme`, `THEME_KEY`) and is now a thin layer over
`plumbnote_common.design.palette` and the shared stylesheet. It adds about 30 lines of rules,
made from the same tokens, for widgets only PlumbDoctor has (timeline rows, finding blocks, mono
panes). The pages use the shared vocabulary (`role`, `variant`, `badge`, `panel`, `navItem`,
`segmented`) and the shared `EmptyState`, `Banner` and `Spinner`. Inline `setStyleSheet` calls are
gone, except the guide's temporary outline around the control it points at.

## Open decisions for the founder

- **Accent.** Emerald (the tile colour) is used here. `plumbnote-common` still lists PlumbDoctor
  with the brand sky, so PlumbDoctor passes emerald as an override. If emerald stays, change
  `APP_ACCENTS["plumbdoctor"]` in `plumbnote-common` and drop the override. If sky is
  preferred, delete the two lines of `ACCENTS` in `theme.py`.
