"""Time PlumbDoctor on synthetic traces of growing size. Writes the numbers in docs/BENCHMARK.md.

usage: python scripts/benchmark.py [--repeat N] [--json OUT.json]

Each trace has STEPS steps with 12 inputs each; the last step misses "email" and holds
"contact_email", and a baseline run of the same shape did receive "email". It times, as the
median of --repeat runs:
  load      trace.load_document on the failed file
  diagnose  diagnose(failed, baseline)
  verify    verify(failed, [contact_email -> email], 20 regression runs, baseline)
  cli       a full `python -m plumbdoctor diagnose FAILED --baseline GOOD` process (wall clock)
For scale it also times `python -c pass` and `python -m plumbdoctor --version` processes.
"""

import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from plumbdoctor import __version__  # noqa: E402
from plumbdoctor.diagnose import diagnose  # noqa: E402
from plumbdoctor.repair import verify  # noqa: E402
from plumbdoctor.trace import load_document  # noqa: E402

SIZES = (10, 100, 1_000, 10_000)


def make_run(steps, broken):
    run = []
    for i in range(steps):
        inputs = {f"field_{k}": f"value-{i}-{k}" for k in range(10)}
        inputs["record_id"] = i
        last = i == steps - 1
        if last and broken:
            inputs["contact_email"] = "customer@example.test"
        else:
            inputs["email"] = "customer@example.test"
        run.append({"name": f"Step {i + 1}", "required": ["record_id", "email"], "inputs": inputs,
                    "status": "failed" if last and broken else "ok", "duration_ms": 10 + i % 7})
    return run


def median_ms(fn, repeat):
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def machine():
    cpu = platform.processor() or platform.machine()
    if sys.platform == "win32":
        try:
            cpu = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor).Name"],
                                 capture_output=True, text=True, timeout=30).stdout.strip() or cpu
        except OSError:
            pass
    elif os.path.exists("/proc/cpuinfo"):
        with open("/proc/cpuinfo") as f:
            cpu = next((line.split(":", 1)[1].strip() for line in f if line.startswith("model name")), cpu)
    return {"cpu": cpu, "cores": os.cpu_count(), "os": platform.platform(),
            "python": platform.python_version(), "plumbdoctor": __version__}


def run(repeat):
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for size in SIZES:
            failed_path, good_path = os.path.join(tmp, "failed.json"), os.path.join(tmp, "good.json")
            with open(failed_path, "w", encoding="utf-8") as f:
                json.dump({"steps": make_run(size, True)}, f)
            with open(good_path, "w", encoding="utf-8") as f:
                json.dump({"steps": make_run(size, False)}, f)
            failed, baseline = load_document(failed_path)[0], load_document(good_path)[0]
            regressions = [{"steps": make_run(size, n % 2 == 0)} for n in range(20)]
            result = diagnose(failed, baseline)
            assert result["missing_field"] == "email" and result["candidates"][0]["source"] == "contact_email"
            assert verify(failed, [("contact_email", "email")], regressions, baseline)["passed"]
            cli = [sys.executable, "-m", "plumbdoctor", "diagnose", failed_path, "--baseline", good_path]
            rows.append({
                "steps": size,
                "file_kb": round(os.path.getsize(failed_path) / 1024),
                "load_ms": median_ms(lambda: load_document(failed_path), repeat),
                "diagnose_ms": median_ms(lambda: diagnose(failed, baseline), repeat),
                "verify_20_ms": median_ms(
                    lambda: verify(failed, [("contact_email", "email")], regressions, baseline), repeat),
                "cli_ms": median_ms(lambda: subprocess.run(cli, cwd=ROOT, capture_output=True), repeat),
            })
    return rows


def table(rows):
    lines = ["| Steps | File | Load | Diagnose | Verify, 20 regression runs | Whole CLI process |",
             "|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['steps']:,} | {r['file_kb']:,} KB | {r['load_ms']:.1f} ms | {r['diagnose_ms']:.2f} ms "
                     f"| {r['verify_20_ms']:.1f} ms | {r['cli_ms']:.0f} ms |")
    return "\n".join(lines)


def main(argv):
    repeat = int(argv[argv.index("--repeat") + 1]) if "--repeat" in argv else 7
    rows = run(repeat)
    info = machine()
    info["python_process_ms"] = median_ms(lambda: subprocess.run([sys.executable, "-c", "pass"]), repeat)
    info["version_process_ms"] = median_ms(
        lambda: subprocess.run([sys.executable, "-m", "plumbdoctor", "--version"], cwd=ROOT, capture_output=True),
        repeat)
    print(json.dumps(info, indent=2))
    print(f"\nMedian of {repeat} runs\n\n" + table(rows))
    if "--json" in argv:
        with open(argv[argv.index("--json") + 1], "w", encoding="utf-8", newline="\n") as f:
            json.dump({"machine": info, "repeat": repeat, "rows": rows}, f, indent=2)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
