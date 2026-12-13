"""Guided tours of PlumbDoctor: one source for `plumbdoctor guide`, the desktop app's ? key and MCP.

Each tour is a list of steps. A step names the desktop screen it is on (page index), the
control it points at (Qt object name, or None) and says what to do, with the CLI equivalent.
"""

# tour id -> (title, summary, steps); step = (page, object name, title, text, command)
TOURS = {
    "start": ("Your first diagnosis", "From a failed run to a verified repair in four steps.", [
        (0, "open-example", "Open a failed run",
         "Click Open example (or Open trace… for your own n8n, Airflow or tool-call export). PlumbDoctor "
         "reads the file locally and masks values that look like secrets.",
         "plumbdoctor diagnose RUN.json"),
        (0, "broken-step", "Find the first broken handoff",
         "The timeline lists every step in order. The highlighted row is the first step that did not "
         "receive an input it needs: start there, not at the step that shows the error.",
         "plumbdoctor timeline RUN.json"),
        (1, "choose-baseline", "Compare with a run that worked",
         "On Evidence, choose a successful run as the baseline. Candidates get stronger evidence: a field "
         "that holds the value the good run had in the missing field ranks first.",
         "plumbdoctor diagnose RUN.json --baseline GOOD.json"),
        (2, "apply-mapping", "Check a repair before you change the workflow",
         "On Repair, simulate the selected mapping on a copy of the recorded inputs, then check older runs "
         "for regressions. Export the result as a report.",
         "plumbdoctor verify RUN.json --map SOURCE=TARGET --regression OLDER.json"),
    ]),
    "trace": ("Trace screen", "Open a run and read its timeline.", [
        (0, "open-trace", "Open a trace",
         "Open trace… reads a PlumbDoctor step file, an n8n execution, an Airflow task-instance list or an "
         "OpenAI-style tool-call transcript. You can also drop a file on the window.",
         "plumbdoctor import RUN.json"),
        (0, "run-picker", "Pick a run",
         "A file with several runs shows a run picker. Each run is diagnosed on its own.",
         "plumbdoctor diagnose RUN.json --run 2"),
        (0, "broken-step", "Read the timeline",
         "Steps are listed in execution order with status and duration. The first broken handoff is "
         "marked: the earliest step that is missing an input.",
         "plumbdoctor timeline RUN.json"),
        (0, "show-secrets", "Secrets stay masked",
         "Values that look like keys, tokens or passwords are masked on screen and in every report. Tick "
         "Show secrets only to check a value on your own screen.",
         None),
    ]),
    "evidence": ("Evidence screen", "See why the step broke and which field should feed it.", [
        (1, "failed-inputs-pane", "What the step received",
         "The left pane shows the inputs the broken step actually received in the failed run.",
         "plumbdoctor diagnose RUN.json"),
        (1, "choose-baseline", "Add a baseline",
         "Choose a run that worked. The right pane shows what the same step received then.",
         "plumbdoctor diagnose RUN.json --baseline GOOD.json"),
        (1, "candidate-table", "Pick a candidate mapping",
         "Candidates are INFERRED: ranked guesses for SOURCE -> TARGET with the reason and a score. "
         "Findings marked CONFIRMED are read straight from the trace.",
         "plumbdoctor diagnose RUN.json --format json"),
        (1, "ask-ai", "Optional: ask AI",
         "Only when you configured a provider in ~/.plumbnote/providers.json. A dialog shows the exact "
         "redacted payload and where it goes before anything is sent. The CLI never calls a provider.",
         None),
    ]),
    "repair": ("Repair screen", "Simulate the fix on recorded runs and export a report.", [
        (2, "apply-mapping", "Simulate the mapping",
         "Applies SOURCE -> TARGET to a copy of the failed run's recorded inputs and diagnoses it again. "
         "Nothing is re-run and nothing is sent anywhere.",
         "plumbdoctor verify RUN.json --map SOURCE=TARGET"),
        (2, "choose-regressions", "Check older runs",
         "Choose a file of older runs and click Check regression runs. A repair is verified only when "
         "none of them breaks.",
         "plumbdoctor verify RUN.json --map SOURCE=TARGET --regression OLDER.json"),
        (2, "repair-badge", "Read the verdict",
         "Pass, Fail or Not verified. \"Verified\" means the mapping fills the missing input in the "
         "recorded runs; you still make the change in your tool and run it.",
         None),
        (2, "export-html", "Export a report",
         "Export JSON, Markdown, HTML or JUnit. Secrets are masked in every format.",
         "plumbdoctor report RUN.json --map SOURCE=TARGET --out report.html"),
    ]),
}


def tour_text(tour_id):
    """One tour as numbered plain-text steps."""
    title, summary, steps = TOURS[tour_id]
    screens = ("Trace", "Evidence", "Repair")
    lines = [f"{title}: {summary}", ""]
    for number, (page, _widget, step_title, text, command) in enumerate(steps, 1):
        lines.append(f"{number}. {step_title}  [{screens[page]} screen]")
        lines.append(f"   {text}")
        if command:
            lines.append(f"   CLI: {command}")
        lines.append("")
    return "\n".join(lines)


def overview():
    lines = ["PlumbDoctor guided tours. Run 'plumbdoctor guide TOUR', or press ? in the desktop app.", ""]
    lines += [f"  {tour_id:<9} {title}: {summary}" for tour_id, (title, summary, _) in TOURS.items()]
    return "\n".join(lines) + "\n"


def full_text():
    """Every tour, for the MCP guide resource."""
    return "# PlumbDoctor guide\n\n" + "\n".join(
        tour_text(tour_id) for tour_id in TOURS)
