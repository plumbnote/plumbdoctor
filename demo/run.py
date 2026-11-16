"""Inspect the first failed input contract in a fictional CRM trace."""
import json
from pathlib import Path

trace = json.loads(Path(__file__).with_name("fixture.json").read_text())
for step in trace:
    print(f"Inspect {step['name']}")
    for field in step["required"]:
        if field not in step["inputs"]:
            print(f"Missing input: {field}")
            print("Observed keys:", ", ".join(step["inputs"]))
            alias = step["aliases"].get(field)
            if alias in step["inputs"]:
                print(f"Candidate mapping: {alias} -> {field}")
            break
    else:
        continue
    break
