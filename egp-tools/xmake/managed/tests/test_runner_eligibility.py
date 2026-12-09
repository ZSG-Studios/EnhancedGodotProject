"""Focused admission checks only; never launches dotnet, testhost or a runtime."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

LANE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LANE))
import runner_eligibility as runner


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        self.environment = mock.patch.dict(os.environ, {}, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def windows(self, identity=None):
        host = mock.patch.object(sys, "platform", "win32")
        actual = mock.patch.object(runner, "windows_identity", return_value=identity or {
            "computer_name": "TEST-SERVER", "product_type": 3, "major": 10, "minor": 0, "build": 26100})
        host.start()
        result = actual.start()
        self.addCleanup(host.stop)
        self.addCleanup(actual.stop)
        return result

    def test_linux_unchanged_without_expected_host(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(runner, "windows_identity") as probe:
            self.assertEqual(runner.check("linux"), {"eligible": True, "platform": "linux", "rule": "native Linux"})
            probe.assert_not_called()

    def test_linux_does_not_probe_windows_when_expected_host_set(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(runner, "windows_identity") as probe:
            self.assertTrue(runner.check("linux", "not-an-admission-for-windows")["eligible"])
            probe.assert_not_called()

    def test_cross_target_rejected(self):
        for host, target in (("linux", "windows"), ("win32", "linux"), ("darwin", "macosx")):
            with self.subTest(host=host, target=target), mock.patch.object(sys, "platform", host):
                with self.assertRaisesRegex(RuntimeError, "native"):
                    runner.check(target, "TEST-SERVER")

    def test_windows_missing_expected_host_fails_before_probe(self):
        probe = self.windows()
        with self.assertRaisesRegex(RuntimeError, runner.EXPECTED_HOST_ENV):
            runner.check("windows")
        probe.assert_not_called()

    def test_windows_bad_expected_identity_fails_before_probe(self):
        probe = self.windows()
        for expected in ("", " TEST-SERVER", "TEST-SERVER ", "*", "server.example", "-SERVER", "SERVER-", "A" * 64):
            with self.subTest(expected=expected), self.assertRaises(RuntimeError):
                runner.check("windows", expected)
        probe.assert_not_called()

    def test_server_explicit_host_case_insensitive_match(self):
        self.windows()
        result = runner.check("windows", "test-server")
        self.assertTrue(result["eligible"])
        self.assertEqual(result["observed"]["product_type"], 3)

    def test_server_requires_actual_matching_identity(self):
        self.windows()
        with self.assertRaisesRegex(RuntimeError, "identity"):
            runner.check("windows", "ANOTHER-SERVER")

    def test_domain_controller_server_product_type(self):
        self.windows({"computer_name": "TEST-SERVER", "product_type": 2})
        self.assertTrue(runner.check("windows", "TEST-SERVER")["eligible"])

    def test_desktop_rejected_even_with_expected_host(self):
        self.windows({"computer_name": "TEST-SERVER", "product_type": 1})
        with self.assertRaisesRegex(RuntimeError, "desktop"):
            runner.check("windows", "TEST-SERVER")

    def test_environment_cannot_spoof_native_role_or_identity(self):
        self.windows({"computer_name": "ACTUAL-DESKTOP", "product_type": 1})
        os.environ.update({runner.EXPECTED_HOST_ENV: "ACTUAL-DESKTOP", "COMPUTERNAME": "TEST-SERVER",
                           "PRODUCT_TYPE": "3", "OS": "Windows Server"})
        with self.assertRaisesRegex(RuntimeError, "desktop"):
            runner.check("windows")

    def test_unknown_or_malformed_product_type_rejected(self):
        probe = self.windows()
        for value in (None, 0, 4, "3", True):
            probe.return_value = {"computer_name": "TEST-SERVER", "product_type": value}
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                runner.check("windows", "TEST-SERVER")

    def test_native_probe_failure_fails_closed(self):
        probe = self.windows()
        probe.side_effect = RuntimeError("native role probe failed")
        with self.assertRaisesRegex(RuntimeError, "probe failed"):
            runner.check("windows", "TEST-SERVER")

    def test_command_boundary_identifies_test_project_and_assembly(self):
        for project in ("C:\\scratch\\Godot.SourceGenerators.Tests.csproj", "/scratch/Godot.SourceGenerators.Tests.dll"):
            self.assertTrue(runner.is_sdk_test_command(["C:\\tools\\dotnet.exe", "test", project, "--no-build"]))

    def test_other_build_commands_unchanged(self):
        for command in ([], ["dotnet"], ["dotnet", "build", "Godot.SourceGenerators.Tests.csproj"],
                        ["dotnet", "test", "Unrelated.Tests.csproj"], ["python", "test", "Godot.SourceGenerators.Tests.csproj"]):
            self.assertFalse(runner.is_sdk_test_command(command))


class ProcessBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("sdk_metadata_under_test", LANE / "metadata.py")
        cls.metadata = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.metadata)
        cls.scratch = Path(os.environ["EGP_SDK_RUNNER_TEST_ROOT"]).resolve()
        cls.scratch.mkdir(parents=True, exist_ok=True)

    def args(self):
        data = self.scratch / self.id().rsplit(".", 1)[-1] / ".egp-data"
        out = data / "managed"
        out.mkdir(parents=True, exist_ok=True)
        return types.SimpleNamespace(root=self.scratch, data_root=data, out=out, cwd=out,
                                     log=out / "test.log", command=["dotnet", "test", "Godot.SourceGenerators.Tests.csproj",
                                                                 "--no-build", "--no-restore"])

    def test_desktop_rejected_before_process_or_log_creation(self):
        args = self.args()
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.dict(os.environ, {runner.EXPECTED_HOST_ENV: "TEST-DESKTOP"}), \
                mock.patch.object(runner, "windows_identity", return_value={"computer_name": "TEST-DESKTOP", "product_type": 1}), \
                mock.patch.object(self.metadata.subprocess, "Popen") as launch:
            with self.assertRaisesRegex(RuntimeError, "desktop"):
                self.metadata.run(args)
            launch.assert_not_called()
        self.assertFalse(args.log.exists())

    def test_missing_expected_host_rejected_before_process(self):
        args = self.args()
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(self.metadata.subprocess, "Popen") as launch:
            with self.assertRaisesRegex(RuntimeError, runner.EXPECTED_HOST_ENV):
                self.metadata.run(args)
            launch.assert_not_called()

    def test_server_and_linux_keep_exact_test_argv(self):
        for platform in ("linux", "win32"):
            with self.subTest(platform=platform):
                args = self.args()
                args.out = args.out / platform
                args.out.mkdir()
                args.log = args.out / "test.log"
                args.cwd = args.out
                with mock.patch.object(sys, "platform", platform), \
                        mock.patch.dict(os.environ, {runner.EXPECTED_HOST_ENV: "TEST-SERVER"}), \
                        mock.patch.object(runner, "windows_identity", return_value={"computer_name": "TEST-SERVER", "product_type": 3}), \
                        mock.patch.object(self.metadata.subprocess, "Popen") as launch, \
                        mock.patch.object(self.metadata.dotnet_contract, "probe", return_value={"sdk": "11.0.101", "framework": "net11.0"}):
                    launch.return_value.pid = 12345
                    launch.return_value.wait.return_value = 0
                    self.assertEqual(self.metadata.run(args), 0)
                    self.assertEqual(launch.call_args.args[0], args.command)
                receipt = json.loads(args.log.with_suffix(".receipt.json").read_text())
                self.assertTrue(receipt["runner_eligibility"]["eligible"])
                self.assertEqual(receipt["command"], args.command)

    def test_prepare_tests_desktop_rejected_before_source_access(self):
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.dict(os.environ, {runner.EXPECTED_HOST_ENV: "TEST-DESKTOP"}), \
                mock.patch.object(runner, "windows_identity", return_value={"computer_name": "TEST-DESKTOP", "product_type": 1}):
            with self.assertRaisesRegex(RuntimeError, "desktop"):
                self.metadata.prepare_tests(types.SimpleNamespace())


if __name__ == "__main__":
    unittest.main()
