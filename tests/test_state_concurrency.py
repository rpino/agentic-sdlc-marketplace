import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

from helpers import ProjectCase, REQS, SCRIPTS, STATE, sdlc_state


PAUSED_APPROVAL = """
from pathlib import Path
import sys
import time
sys.path.insert(0, sys.argv[1])
import sdlc_state

def confirm(*args):
    Path(sys.argv[2]).touch()
    deadline = time.monotonic() + 20
    while not Path(sys.argv[3]).exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("confirmation checkpoint timed out")
        time.sleep(0.02)
    return "terminal"

sdlc_state.require_human = confirm
sdlc_state.main(["approve", "requirements", "--by", "Ana"])
"""


COORDINATED_ISSUE = """
from pathlib import Path
import sys
import time
sys.path.insert(0, sys.argv[1])
import sdlc_state

checkpoint = Path(sys.argv[2])
original_load = sdlc_state.load
original_lock = getattr(sdlc_state, "project_lock", None)

def observe_lock(root):
    checkpoint.with_suffix(".enter").touch()
    return original_lock(root)

def observe_load(*args, **kwargs):
    root, state = original_load(*args, **kwargs)
    checkpoint.with_suffix(".read").touch()
    if original_lock is None:
        checkpoint.with_suffix(".enter").touch()
    deadline = time.monotonic() + 20
    while not checkpoint.with_suffix(".continue").exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("issue checkpoint timed out")
        time.sleep(0.02)
    return root, state

if original_lock is not None:
    sdlc_state.project_lock = observe_lock
sdlc_state.load = observe_load
sdlc_state.main(["issue", "add", "requirements", sys.argv[3]])
"""


class StateConcurrency(ProjectCase):
    def start(self, args):
        worker = subprocess.Popen([sys.executable, "-B", *args], cwd=self.dir,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)

        def cleanup():
            if worker.poll() is None:
                worker.kill()
            worker.communicate()

        self.addCleanup(cleanup)
        return worker

    def finish(self, worker):
        output, errors = worker.communicate(timeout=20)
        return worker.returncode, output, errors

    def wait_for(self, paths):
        deadline = time.monotonic() + 15
        while not all(path.exists() for path in paths):
            if time.monotonic() >= deadline:
                self.fail("worker checkpoint timed out")
            time.sleep(0.02)

    def pending_requirements(self):
        self.init_project("--type", "bugfix")
        self.write(*REQS)
        self.run_state("set-status", "requirements", "in_review")

    def paused_approval(self, suffix, release):
        ready = Path(self.dir, f"ready-{suffix}")
        worker = self.start(["-c", PAUSED_APPROVAL, SCRIPTS, str(ready), str(release)])
        return worker, ready

    def test_two_processes_preserve_both_issues_and_history(self):
        self.init_project("--type", "bugfix")
        before = self.state()
        messages = ["First concurrent issue", "Second concurrent issue"]
        first, second = (Path(self.dir, f"issue-{i}") for i in (1, 2))
        worker_one = self.start(["-c", COORDINATED_ISSUE, SCRIPTS, str(first), messages[0]])
        self.wait_for([first.with_suffix(".read")])
        worker_two = self.start(["-c", COORDINATED_ISSUE, SCRIPTS, str(second), messages[1]])
        self.wait_for([second.with_suffix(".enter")])
        first.with_suffix(".continue").touch()
        code, output, errors = self.finish(worker_one)
        self.assertEqual(code, 0, output + errors)
        self.wait_for([second.with_suffix(".read")])
        second.with_suffix(".continue").touch()
        code, output, errors = self.finish(worker_two)
        self.assertEqual(code, 0, output + errors)
        state = self.state()
        phase = state["features"][state["active_feature"]]["phases"]["requirements"]
        self.assertCountEqual([i["text"] for i in phase["open_issues"]], messages)
        self.assertEqual(len({i["id"] for i in phase["open_issues"]}), 2)
        expected = [f'{i["id"]}: {i["text"]}' for i in phase["open_issues"]]
        self.assertCountEqual([event["note"] for event in state["history"]
                               if event["event"] == "issue_added"], expected)
        self.assertEqual(state["revision"], before["revision"] + 2)

    def test_competing_initializations_only_create_one_project(self):
        workers = [self.start([STATE, "init", title, "--type", "bugfix"])
                   for title in ("First project", "Second project")]
        results = [self.finish(worker) for worker in workers]
        self.assertCountEqual([result[0] for result in results], [0, 1])
        self.assertIn("already exists", next(result[2] for result in results if result[0]))
        state = self.state()
        self.assertEqual(state["revision"], 1)
        self.assertEqual(sum(e["event"] == "project_created" for e in state["history"]), 1)

    def test_legacy_revision_and_read_only_status(self):
        self.init_project("--type", "bugfix")
        path = Path(self.dir, ".sdlc", "state.json")
        legacy = self.state()
        legacy.pop("revision", None)
        path.write_text(json.dumps(legacy), encoding="utf-8")
        before = path.read_bytes()
        self.run_state("status", "--json")
        self.assertEqual(path.read_bytes(), before)
        self.run_state("issue", "add", "requirements", "Updated legacy state")
        self.assertEqual(self.state()["revision"], 1)

    def test_failed_save_does_not_emit_success_or_change_state(self):
        self.init_project("--type", "bugfix")
        state = Path(self.dir, ".sdlc", "state.json")
        before = state.read_bytes()
        output, errors = io.StringIO(), io.StringIO()
        cwd = os.getcwd()
        try:
            os.chdir(self.dir)
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
                    patch.object(sdlc_state.os, "replace", side_effect=OSError("simulated save failure")):
                with self.assertRaises(SystemExit) as denied:
                    sdlc_state.main(["issue", "add", "requirements", "Must not be recorded"])
        finally:
            os.chdir(cwd)
        self.assertNotEqual(denied.exception.code, 0)
        self.assertNotIn("Added", output.getvalue())
        self.assertIn("simulated save failure", errors.getvalue())
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(list(state.parent.glob("*.tmp")), [])

    def test_pending_confirmation_allows_update_and_rejects_outdated_decision(self):
        self.pending_requirements()
        release = Path(self.dir, "confirm")
        worker, ready = self.paused_approval("one", release)
        self.wait_for([ready])
        issue = self.start([STATE, "issue", "add", "requirements", "Added during confirmation"])
        code, output, errors = self.finish(issue)
        self.assertEqual(code, 0, output + errors)
        after_issue = self.state()
        release.touch()
        code, output, errors = self.finish(worker)
        self.assertNotEqual(code, 0, output)
        self.assertIn("state changed", errors)
        self.assertEqual(self.state(), after_issue)

    def test_two_confirmations_record_at_most_one_approval(self):
        self.pending_requirements()
        release = Path(self.dir, "confirm")
        approvals = [self.paused_approval(suffix, release) for suffix in ("one", "two")]
        self.wait_for([ready for _, ready in approvals])
        release.touch()
        results = [self.finish(worker) for worker, _ in approvals]
        self.assertCountEqual([result[0] for result in results], [0, 1])
        self.assertIn("state changed", next(result[2] for result in results if result[0]))
        self.assertEqual(sum(e["event"] == "approved" for e in self.state()["history"]), 1)
