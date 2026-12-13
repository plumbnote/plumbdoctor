# PlumbDoctor startup audit

How long the desktop app takes to show its first painted window, before and after the redesign
on the shared Plumbnote design system. The rule for the redesign was "no slower".

## Method

- [`scripts/measure_startup.py`](../scripts/measure_startup.py) `<repo root> <runs>` starts a
  fresh Python process per run with the real platform plugin (not offscreen). It runs
  `plumbdoctor.gui.app.main()` with temporary settings and the update check off, and stops once
  `MainWindow.show()` has painted its first frame. It reports four times:
  - interpreter start;
  - imports;
  - build, from the end of the imports to `show()`;
  - first paint, measured from process spawn.
- Run 1 follows deleted `plumbdoctor/__pycache__` folders. Runs 2 to 11 are warm, and the report
  gives their median and minimum.
- "Before" is a copy of the feature-parity branch (9179091); "after" is this branch. Each ran
  11 times, in two rounds that alternated before and after.
- Machine: LENOVO 82Y3, Intel i7-13700H, Windows 11, 150% display scale, Python 3.11.8,
  PySide6 6.12. Measured from source; the packaged exe was not built or timed.

## Results (warm median of 10 runs, ms)

| Round | Version | Interpreter | Imports | Build | First paint | Fastest |
|---|---|---:|---:|---:|---:|---:|
| 1 | before | 291 | 882 | 1324 | **2926** | 2517 |
| 1 | after | 295 | 960 | 406 | **2040** | 1726 |
| 2 | before | 338 | 955 | 1256 | **2815** | 2367 |
| 2 | after | 244 | 816 | 401 | **1816** | 1620 |

The window appears about 0.9 s (30–35%) sooner. Imports take about the same time; the
`plumbnote_common` import adds roughly 50 ms. The gain is in the build.

## Where the time went, and what changed

- **Font fallback scan.** The old stylesheet named `"Segoe UI", sans-serif`. On the first text
  layout, Qt looked up the missing alias by scanning every installed font: the first `QLabel`
  took 243 ms. The new stylesheet names one bundled family (Inter, or JetBrains Mono for code),
  loaded by `plumbnote_common.qt.load_fonts()`. The first label now takes 23 ms, and
  `tests/test_design_system.py` rejects any fallback list in the stylesheet. On macOS CI, Qt
  printed the warning "Populating font family aliases took 67 ms. Replace uses of missing font
  family…".
- **Styling once.** The palette and stylesheet are applied before `MainWindow` builds its
  widgets, so each widget is polished once instead of twice. `theme.apply()` also skips
  `setStyleSheet` when the sheet has not changed. The window constructor went from about 1.25 s
  to 0.22–0.36 s in-process.

## Caveats

- **The first run is noisy, and the two versions affect each other.** The cost of the font scan
  seems to depend on which process ran just before. A cold "before" run took 1.7–1.9 s when it
  came straight after an "after" run, and 2.7–2.9 s when it came after another "before" run.
  Three cold "after" runs back to back took 1.83, 1.88 and 2.18 s. The warm medians above,
  measured within one version, are the fair comparison.
- **Only Windows was measured.** The font-scan cost is largest on machines with many fonts.
  Linux and macOS were not timed.
