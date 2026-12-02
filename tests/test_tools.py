import shlex
import sys

import pytest

from tools import Repo

PY = shlex.quote(sys.executable)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    return Repo(root, f"{PY} -c \"print('ok')\"")


def test_write_then_read_is_tracked(repo):
    repo.write_file("src/a.py", "x = 1\n")
    assert repo.read_file("src/a.py") == "x = 1\n"
    assert repo.written == {"src/a.py"}


@pytest.mark.parametrize("path", [
    "../outside.txt", "/etc/passwd", ".git/config", "sub/.git/hooks/x", ".env", "app/.env.local",
])
def test_forbidden_paths_are_rejected(repo, path):
    with pytest.raises(ValueError):
        repo.write_file(path, "bad")
    with pytest.raises(ValueError):
        repo.read_file(path)


def test_symlink_leaving_repo_is_rejected(repo, tmp_path):
    (tmp_path / "secret").write_text("s")
    (repo.root / "link").symlink_to(tmp_path / "secret")
    with pytest.raises(ValueError):
        repo.read_file("link")


def test_large_file_is_refused(repo):
    (repo.root / "big").write_text("a" * 200_000)
    with pytest.raises(ValueError):
        repo.read_file("big")


def test_run_tests_reports_pass_and_fail(repo):
    assert repo.run_tests() == (True, "ok\n")
    repo.test_command = f"{PY} -c \"raise SystemExit(3)\""
    assert repo.run_tests()[0] is False


def test_test_command_cannot_see_secrets(repo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("JIRA_API_TOKEN", "jira-secret")
    repo.test_command = f"{PY} -c \"import os; print(os.environ.get('ANTHROPIC_API_KEY'), os.environ.get('JIRA_API_TOKEN'))\""
    assert repo.run_tests()[1] == "None None\n"


def test_agent_tool_returns_error_text_instead_of_crashing(repo):
    read = {t.name: t for t in repo.agent_tools()}["read_file"]
    assert read.invoke({"path": "../x"}).startswith("Error:")
    assert read.invoke({"path": "missing.py"}).startswith("Error:")


def test_missing_test_command_is_a_failure_not_a_crash(repo):
    repo.test_command = "no-such-program-xyz"
    passed, output = repo.run_tests()
    assert passed is False and "no-such-program-xyz" in output


def test_search_and_folder_listing(repo):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=repo.root, check=True)
    repo.write_file("a/one.py", "def invoice_total():\n    pass\n")
    repo.write_file("b/two.py", "x = 1\n")
    (repo.root / ".env").write_text("invoice_total=secret\n")
    found = repo.search_files("invoice_total")
    assert "a/one.py:1:" in found and "secret" not in found
    assert repo.search_files("nothing-like-this") == "No matches."
    assert repo.list_files("b").split() == ["b/two.py"]
    with pytest.raises(ValueError):
        repo.list_files("../..")


def test_timeout_is_configurable_and_reported(repo):
    slow = Repo(repo.root, f"{PY} -c \"import time; time.sleep(5)\"", timeout=1)
    assert slow.run_tests() == (False, "Tests timed out after 1 seconds")
