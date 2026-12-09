"""The submission wait polls with short connections and stops at a terminal job."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REMOTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REMOTE))
spec = importlib.util.spec_from_file_location("server_pipeline_wait", REMOTE / "server_pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


class FakeClient:
    def __init__(self, folder, answers):
        self.folder = Path(folder)
        self.answers = list(answers)
        self.calls = []

    def ps(self, script, label, timeout=None):
        self.calls.append((label, timeout))
        answer = self.answers.pop(0)
        if answer == "timeout":
            raise subprocess.TimeoutExpired(["ssh"], timeout)
        code, text = answer
        (self.folder / (label + ".stdout.log")).write_text(text)
        return code


class WaitPolling(unittest.TestCase):
    def run_wait(self, answers):
        with tempfile.TemporaryDirectory() as folder:
            client = FakeClient(folder, answers)
            sleeps = []
            pipeline.wait_for_terminal(client, "C:/x/pipeline/submissions/s", sleep=sleeps.append)
            return client, sleeps

    def test_returns_when_terminal_without_further_connections(self):
        client, sleeps = self.run_wait([(0, "WORKING\r\n"), (0, "WORKING\r\n"), (0, "TERMINAL\r\n"), (0, "WORKING\r\n")])
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(sleeps, [pipeline.WAIT_POLL_SECONDS] * 2)
        self.assertTrue(all(timeout == pipeline.WAIT_PROBE_TIMEOUT_SECONDS for _, timeout in client.calls))

    def test_transport_failure_and_timeout_are_retried(self):
        client, _ = self.run_wait([(255, ""), "timeout", (0, "WORKING\n"), (0, "TERMINAL\n")])
        self.assertEqual(len(client.calls), 4)

    def test_lost_controller_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "Controller lost"):
            self.run_wait([(0, "LOST\n")])

    def test_persistent_transport_failure_stops(self):
        with self.assertRaisesRegex(RuntimeError, "use collect"):
            self.run_wait([(255, "")] * pipeline.WAIT_TRANSPORT_FAILURES)

    def test_probe_script_does_not_loop_on_the_server(self):
        script = pipeline.wait_probe_script("C:/x/pipeline/submissions/s")
        self.assertNotIn("while", script.lower())


if __name__ == "__main__":
    unittest.main()
