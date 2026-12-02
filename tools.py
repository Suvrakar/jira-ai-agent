"""Repository tools: the only things the agent is able to do."""
import functools
import os
import shlex
import subprocess
from pathlib import Path

from langchain_core.tools import StructuredTool

MAX_FILE_CHARS = 100_000
SECRET_MARKS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "WEBHOOK")


class Repo:
    def __init__(self, path, test_command: str, timeout: int = 600):
        self.root = Path(path).resolve()
        self.test_command = test_command
        self.timeout = timeout
        self.written: set[str] = set()

    def _resolve(self, path: str) -> Path:
        full = (self.root / path).resolve()
        if not full.is_relative_to(self.root):
            raise ValueError(f"{path} is outside the repository")
        parts = full.relative_to(self.root).parts
        if any(p == ".git" or p.startswith(".env") for p in parts):
            raise ValueError(f"{path} is protected")
        return full

    def _git(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True,
                              text=True, errors="replace")

    def list_files(self, folder: str = "") -> str:
        """List files, optionally only under one folder. Ignored files are left out."""
        under = str(self._resolve(folder or ".").relative_to(self.root))
        done = self._git("ls-files", "--cached", "--others", "--exclude-standard", "--", under)
        return done.stdout[:20_000] + ("\n(cut: list a folder)" if len(done.stdout) > 20_000 else "")

    def search_files(self, pattern: str) -> str:
        """Search file contents with a regular expression; returns path:line:text."""
        done = self._git("grep", "-n", "-I", "-E", "--untracked", "-e", pattern,
                         "--", ".", ":(exclude,glob)**/.env*")
        if done.returncode > 1:
            raise ValueError(done.stderr.strip())
        return done.stdout[:20_000] or "No matches."

    def read_file(self, path: str) -> str:
        """Read a text file. The path is relative to the repository root."""
        text = self._resolve(path).read_text()
        if len(text) > MAX_FILE_CHARS:
            raise ValueError(f"{path} is too large to edit safely")
        return text

    def write_file(self, path: str, content: str) -> str:
        """Create or replace a file with the complete new content."""
        full = self._resolve(path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content)
        self.written.add(str(full.relative_to(self.root)))
        return f"Wrote {path}"

    def run_tests(self) -> tuple[bool, str]:
        env = {k: v for k, v in os.environ.items() if not any(m in k for m in SECRET_MARKS)}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            done = subprocess.run(shlex.split(self.test_command), cwd=self.root, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace", timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return False, f"Tests timed out after {self.timeout} seconds"
        except OSError as error:
            return False, f"Could not run the test command: {error}"
        return done.returncode == 0, done.stdout[-5000:]

    def agent_tools(self) -> list:
        def run_tests() -> str:
            """Run the project's test command and return the result."""
            passed, output = self.run_tests()
            return f"{'PASSED' if passed else 'FAILED'}\n{output}"

        def safe(func):
            @functools.wraps(func)  # keeps the signature for the tool schema
            def wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)
                except (ValueError, OSError, subprocess.SubprocessError) as error:
                    return f"Error: {error}"
            return wrapper

        funcs = [self.list_files, self.search_files, self.read_file, self.write_file, run_tests]
        return [StructuredTool.from_function(safe(f)) for f in funcs]
