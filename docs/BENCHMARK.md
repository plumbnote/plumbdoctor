# Benchmark

How long PlumbDoctor takes on runs of growing size. Every number below comes from one run of
[`scripts/benchmark.py`](../scripts/benchmark.py) on the machine described here; the raw output
is in [`benchmark/2026-12-13-windows.json`](benchmark/2026-12-13-windows.json). Run it yourself:

```sh
python scripts/benchmark.py --repeat 7 --json my-machine.json
```

## Machine

- Lenovo laptop (model 82Y3), 13th Gen Intel Core i7-13700H (20 logical cores), 31.7 GB RAM,
  KIOXIA NVMe SSD
- Windows 11 (build 26300), Python 3.11.8, PlumbDoctor 1.2.0 plus this branch's changes
- Measured on 13 December 2026, on battery or mains not controlled, other apps open

## Method

The script writes synthetic traces in PlumbDoctor's step format: every step has 12 inputs and
requires `record_id` and `email`; the **last** step misses `email` and holds `contact_email`, so
the whole run is walked before the break is found. A baseline run of the same shape did receive
`email`. For each size it checks the answer (`email` missing, `contact_email` ranked first, the
repair verified), then takes the **median of 7 runs** of:

- **Load:** `load_document` reads and validates the failed file.
- **Diagnose:** `diagnose(failed, baseline)` on the loaded runs.
- **Verify:** `verify` with `contact_email -> email` on the failed run and 20 regression runs of
  the same size.
- **Whole CLI process:** `python -m plumbdoctor diagnose FAILED --baseline GOOD` as a new
  process, wall clock, including Python start-up.

## Results

| Steps | File | Load | Diagnose | Verify, 20 regression runs | Whole CLI process |
|---:|---:|---:|---:|---:|---:|
| 10 | 4 KB | 0.9 ms | 0.06 ms | 4.6 ms | 860 ms |
| 100 | 39 KB | 1.3 ms | 0.11 ms | 27.3 ms | 994 ms |
| 1,000 | 406 KB | 14.3 ms | 1.63 ms | 464.7 ms | 965 ms |
| 10,000 | 4,176 KB | 125.5 ms | 14.97 ms | 4716.7 ms | 1327 ms |

For scale, on the same machine a bare `python -c pass` process took 397 ms and
`python -m plumbdoctor --version` 893 ms (medians of 7).

## What it means

- **The diagnosis itself is instant.** Under 2 ms up to 1,000 steps, 15 ms at 10,000. Real
  automation runs are usually far below 1,000 steps.
- **A CLI call costs about a second on this machine, almost all of it start-up**: Python itself
  takes ~0.4 s here and importing PlumbDoctor another ~0.5 s, before any trace is read. In the
  desktop app and the MCP server that cost is paid once.
- **Verification grows with steps × regression runs.** 21 runs of 10,000 steps take about 4.7 s;
  at the sizes real runs have (tens to hundreds of steps) it stays well under half a second.

These are single-machine numbers, not a guarantee. Windows process start-up is slower than on
Linux or macOS, and antivirus scanning can add to it.
