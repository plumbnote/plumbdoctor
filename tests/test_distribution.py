"""server.json, the Claude Code plugin, the GitHub Action and its comment script, the examples
and the docs site: the files that ship PlumbDoctor stay consistent and work."""

import importlib.util
import json
import os
import re
import shlex
import shutil

import pytest

from plumbdoctor import __version__
from plumbdoctor.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _json(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


def _text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _module(*parts):
    spec = importlib.util.spec_from_file_location(parts[-1][:-3], os.path.join(ROOT, *parts))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- MCP Registry --------------------------------------------------------------------------------

def test_server_json_names_this_package_and_version():
    server = _json("server.json")
    assert server["name"] == "io.github.plumbnote/plumbdoctor"
    assert server["repository"]["url"] == "https://github.com/plumbnote/plumbdoctor"
    assert len(server["description"]) <= 100
    (package,) = server["packages"]
    assert (package["registryType"], package["identifier"]) == ("pypi", "plumbdoctor")
    assert server["version"] == package["version"] == __version__
    assert package["packageArguments"] == [{"type": "positional", "value": "mcp"}]


def test_readme_carries_the_mcp_registry_marker():
    # PyPI shows the README; the registry checks it for this line to prove ownership.
    assert "mcp-name: io.github.plumbnote/plumbdoctor" in _text("README.md")


def test_publish_workflow_lists_the_server_after_the_pypi_upload():
    workflow = _text(".github", "workflows", "publish.yml")
    job = workflow[workflow.index("  mcp-registry:"):]
    assert "needs: publish" in job and "id-token: write" in job
    assert "mcp-publisher login github-oidc" in job and "mcp-publisher publish" in job


# --- Claude Code plugin --------------------------------------------------------------------------

def test_plugin_manifests_agree_with_the_package():
    plugin = os.path.join("plugins", "plumbdoctor")
    for manifest in (_json(plugin, "plugin.json"), _json(plugin, ".claude-plugin", "plugin.json")):
        assert manifest["name"] == "plumbdoctor" and manifest["version"] == __version__
    server = _json(plugin, "mcp.json")["mcpServers"]["plumbdoctor"]
    assert server["command"] == "uvx" and server["args"] == [f"plumbdoctor@{__version__}", "mcp"]
    marketplace = _json(".claude-plugin", "marketplace.json")
    (entry,) = marketplace["plugins"]
    assert entry["name"] == "plumbdoctor" and entry["source"] == "./plugins/plumbdoctor"


def test_plugin_skill_is_the_packaged_skill():
    assert _text("plugins", "plumbdoctor", "skills", "plumbdoctor", "SKILL.md") == \
        _text("plumbdoctor", "skill", "SKILL.md")


# --- GitHub Action -------------------------------------------------------------------------------

def test_action_installs_from_pypi_and_runs_diagnose():
    action = _text("action.yml")
    assert re.search(r"package:\n(?:.*\n){2}\s+default: plumbdoctor\n", action)
    assert "python -m pip install" in action
    assert 'args=(diagnose "$PD_TRACE")' in action
    for report in ("report.md", "report.html", "junit.xml", "report.json"):
        assert report in action
    assert "GITHUB_STEP_SUMMARY" in action and "scripts/action_comment.py" in action
    assert "uses: ./" in _text(".github", "workflows", "action.yml")


class FakeGitHub:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, method, url, body=None):
        self.calls.append((method, url, body))
        if method == "GET":
            page = int(re.search(r"[?&]page=(\d+)", url).group(1))
            return 200, self.pages[page - 1] if page <= len(self.pages) else []
        return (200 if method == "PATCH" else 201), {}


def test_action_comment_posts_once_then_updates():
    comment = _module("scripts", "action_comment.py")
    github = FakeGitHub([[{"id": 1, "body": "someone else"}]])
    result = comment.upsert_comment(github, "o/r", 7, "# report", key="plumbdoctor-report")
    assert result == {"ok": True, "status": 201, "updated": False}
    method, url, body = github.calls[-1]
    assert (method, url) == ("POST", "https://api.github.com/repos/o/r/issues/7/comments")
    assert body["body"].startswith("<!-- plumbdoctor-report:plumbdoctor-report -->\n# report")

    ours = {"id": 42, "body": comment.marker("plumbdoctor-report") + "\nold"}
    github = FakeGitHub([[{"id": n, "body": "x"} for n in range(100)], [ours]])
    result = comment.upsert_comment(github, "o/r", 7, "new", key="plumbdoctor-report")
    assert result["updated"] is True
    assert github.calls[-1][:2] == ("PATCH", "https://api.github.com/repos/o/r/issues/comments/42")


def test_action_comment_never_fails_the_job(tmp_path, monkeypatch, capsys):
    comment = _module("scripts", "action_comment.py")
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 3}}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(comment, "_github", lambda token: lambda *a, **k: (403, None))
    assert comment.main([str(tmp_path / "missing.md")]) == 0  # no report file: a warning
    (tmp_path / "r.md").write_text("x", encoding="utf-8")
    assert comment.main([str(tmp_path / "r.md")]) == 0  # forks: read-only token, a warning
    out = capsys.readouterr().out
    assert out.count("::warning") == 2 and "HTTP 403" in out
    event.write_text("{}", encoding="utf-8")
    assert comment.main([str(tmp_path / "r.md")]) == 0
    assert "not a pull request" in capsys.readouterr().out


# --- examples ------------------------------------------------------------------------------------

def _example_commands():
    for folder in sorted(os.listdir(os.path.join(ROOT, "examples"))):
        readme = os.path.join(ROOT, "examples", folder, "README.md")
        if os.path.isfile(readme):
            for block in re.findall(r"```sh\n(.*?)```", _text("examples", folder, "README.md"), re.S):
                for line in block.splitlines():
                    if line.startswith("plumbdoctor "):
                        yield folder, line


EXAMPLE_COMMANDS = list(_example_commands())


def test_every_example_folder_has_a_readme_with_commands():
    folders = [d for d in os.listdir(os.path.join(ROOT, "examples")) if os.path.isdir(os.path.join(ROOT, "examples", d))]
    assert len(folders) >= 5
    assert {folder for folder, _ in EXAMPLE_COMMANDS} == set(folders)


@pytest.mark.parametrize("folder,command", EXAMPLE_COMMANDS)
def test_example_commands_run(tmp_path, monkeypatch, folder, command):
    shutil.copytree(os.path.join(ROOT, "examples"), tmp_path / "examples")
    monkeypatch.chdir(tmp_path / "examples" / folder)
    argv = shlex.split(command)[1:]
    assert main(argv) in (0, 1), command  # 1 is the expected answer for a broken run
    if "--out" in argv:
        assert os.path.getsize(argv[argv.index("--out") + 1]) > 0


# --- docs site -----------------------------------------------------------------------------------

def test_docs_site_builds_with_working_internal_links(tmp_path):
    pytest.importorskip("markdown")
    site = _module("scripts", "build_site.py")
    out = tmp_path / "site"
    site.build(str(out))
    for page in ("index.html", "QUICKSTART.html", "CONNECT_YOUR_AGENT.html", "TROUBLESHOOTING.html",
                 "BENCHMARK.html", "PRIVACY.html", "blog/index.html", "blog/2026-12-13-plumbdoctor-1-2-0.html"):
        assert (out / page).is_file(), page
    for html_file in out.rglob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        for target in re.findall(r'(?:href|src)="([^"#]+)', text):
            if not re.match(r"^[a-z]+:", target):
                assert (html_file.parent / target).exists(), f"{html_file.name}: {target}"
        assert "stepan" + "4002" not in text  # split so the old name is not written out
    assert "2026-12-13-plumbdoctor-1-2-0.html" in (out / "blog" / "index.html").read_text(encoding="utf-8")


def test_benchmark_page_matches_the_recorded_run():
    data = _json("docs", "benchmark", "2026-12-13-windows.json")
    page = _text("docs", "BENCHMARK.md")
    assert data["machine"]["cpu"] in page.replace("13th Gen Intel Core", "13th Gen Intel(R) Core(TM)")
    for row in data["rows"]:
        assert f"| {row['steps']:,} | {row['file_kb']:,} KB | {row['load_ms']:.1f} ms | {row['diagnose_ms']:.2f} ms " \
               f"| {row['verify_20_ms']:.1f} ms | {row['cli_ms']:.0f} ms |" in page


def test_benchmark_script_runs(monkeypatch):
    bench = _module("scripts", "benchmark.py")
    monkeypatch.setattr(bench, "SIZES", (5,))
    (row,) = bench.run(repeat=1)
    assert row["steps"] == 5 and row["diagnose_ms"] >= 0
