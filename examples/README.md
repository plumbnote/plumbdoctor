# Examples

Each folder is a small, runnable case with synthetic data. Install PlumbDoctor
(`pipx install plumbdoctor`, or `pip install -e .` in this repository), `cd` into a folder and run
the commands in its README. `tests/test_examples.py` runs every command listed in these READMEs.

| Folder | What it shows |
|---|---|
| [n8n-crm-sync](n8n-crm-sync/) | An n8n run that lost a field: diagnose, compare with a good run, verify a fix on older runs |
| [airflow-failed-task](airflow-failed-task/) | An Airflow DAG run where the export has no error text: what PlumbDoctor can and cannot tell |
| [agent-tool-calls](agent-tool-calls/) | An agent called a tool with the wrong argument name |
| [custom-steps](custom-steps/) | A hand-written trace in PlumbDoctor's own step format, with a declared alias |
| [ci-reports](ci-reports/) | The same diagnosis as Markdown, HTML, JSON and JUnit for CI |

Exit codes: `0` nothing broken / repair verified, `1` broken handoff / repair not verified,
`2` bad input. So `diagnose` on a failed run exits `1` on purpose.
