"""The dashboard's engine: run the command line agent as a child process and answer it."""
import codecs
import os
import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).parent
APPROVE, MINUTES = "[y/N] ", "Your review time in minutes: "


def command(ticket="", repo=None, dry_run=False, check=False, demo=False,
            real=False) -> list[str]:
    if demo:
        return [sys.executable, "-u", "demo.py"] + (["--real"] if real else [])
    args = [sys.executable, "-u", "main.py", ticket]
    args += ["--repo", repo] if repo else []
    args += ["--dry-run"] if dry_run else []
    return args + (["--check"] if check else [])


class Run:
    def __init__(self, args: list[str]):
        self.output, self.approved, self._minutes = "", False, 0
        self._lock = threading.RLock()
        self._process = subprocess.Popen(
            args, cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, start_new_session=True)  # own group, so stop() gets it all
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        while chunk := os.read(self._process.stdout.fileno(), 4096):
            with self._lock:
                self.output += decode(chunk)
                if self.approved and self.output.endswith(MINUTES):
                    self._send(f"{self._minutes:g}")
        self._process.wait()

    def _send(self, answer: str):
        self.output += answer + "\n"
        try:
            self._process.stdin.write((answer + "\n").encode())
            self._process.stdin.flush()
        except OSError:  # it has already exited
            pass

    @property
    def running(self) -> bool:
        return self._reader.is_alive()

    @property
    def code(self):
        return None if self.running else self._process.returncode

    def waiting(self) -> str | None:
        if not self.running:
            return None
        if self.output.endswith(APPROVE):
            return "approve"
        return "minutes" if self.output.endswith(MINUTES) else None

    def approve(self, minutes: float):
        with self._lock:
            if self.waiting() == "approve":
                self.approved, self._minutes = True, max(minutes, 0)
                self._send("y")

    def reject(self):
        with self._lock:
            if self.waiting() == "approve":
                self._send("n")

    def stop(self):
        try:
            os.killpg(self._process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def sections(output: str) -> dict:
    """Split the agent's output into what each tab shows."""
    parts = {"progress": output.strip(), "diff": "", "tests": "", "message": ""}
    head, found, rest = output.partition("\n--- DIFF ---\n")
    if not found:
        return parts
    parts["diff"], _, rest = rest.partition("\n--- TESTS: ")
    tests, _, rest = rest.partition("\n--- MESSAGE ---\n")
    parts["tests"] = tests.replace(" ---", "", 1).strip()
    ends = [m.start() for m in re.finditer(r"\n(Approve: |Dry run: )", rest)]
    end = ends[-1] if ends else len(rest)
    parts["message"] = rest[:end].strip()
    parts["diff"] = parts["diff"].strip("\n")
    parts["progress"] = f"{head.strip()}\n{rest[end:]}".strip()
    return parts


def repo_names(config: dict) -> list[str]:
    return sorted(key[len("REPO_PATH_"):].lower().replace("_", "-")
                  for key, value in config.items() if key.startswith("REPO_PATH_") and value)


def history(path) -> list[dict]:
    if not Path(path).exists():
        return []
    header, *rows = load_workbook(path, read_only=True).active.values
    return [dict(zip(header, row)) for row in rows]


def hours_by_ticket(rows: list[dict]) -> list[dict]:
    """Estimate (8-hour days) against logged time; QA rounds add up."""
    tickets = {}
    for row in rows:
        item = tickets.setdefault(row["Ticket"], {"Ticket": row["Ticket"], "Estimate": 0.0, "Logged": 0.0})
        try:
            item["Estimate"] = float(row["Estimate (man-days)"]) * 8
        except (TypeError, ValueError):
            pass
        item["Logged"] += ((row["Agent minutes"] or 0) + (row["Review minutes"] or 0)) / 60
    return [{**item, "Logged": round(item["Logged"], 1)} for item in tickets.values()]
