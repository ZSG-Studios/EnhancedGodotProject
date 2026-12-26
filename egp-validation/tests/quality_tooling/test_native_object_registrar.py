"""Portable registrar controls using actual applicators and synthetic observations."""

import unittest

from test_native_object_flow import HELPERS, HERE
import test_native_object_observations as observation_fixture
from test_native_wayland_helper import lua_literal, run_lua51


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise AssertionError(f"Expected one registrar fixture hook for {old!r}")
    return source.replace(old, new, 1)


class NativeObjectRegistrarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = observation_fixture.NativeObjectObservationTests
        base.setUpClass()
        cls.library = base.library
        setup, marker, _ = base.program.partition("\nlocal control, row = fixture.control")
        if not marker:
            raise AssertionError("Expected the complete compiler observation fixture boundary")
        setup = replace_once(setup, 'recipes[key] = {name=key, files={file}, includedirs={}',
                             'recipes[key] = {name=key, files={file}, includedirs={}, exports={}')
        setup = replace_once(setup, "local records, mp3_flags", "local configured = {}\nlocal records, mp3_flags")
        setup = replace_once(setup, "    callback.configure(target)",
                             "    callback.configure(target)\n    configured[owner] = target")
        setup = replace_once(setup, '"/fixture/bcdec.h"}, exports', 'join(mirror, "bcdec.h")}, exports')
        setup = replace_once(setup, 'present["/fixture/bcdec.h"]', 'present[join(mirror, "bcdec.h")]')
        helpers = {
            name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig")
            for name in ("native_object_registrar", "native_graph_comparison")
        }
        spec = (HERE / "native_object_registrar_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = setup + f"\nlocal registrar_modules = {lua_literal(helpers)}\n" + spec

    def exercise(self, *controls):
        libraries = {
            "linux": ["pthread", "dl", "rt", "m"],
            "windows": ["kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"],
        }
        for platform in libraries:
            for control in controls:
                with self.subTest(platform=platform, control=control):
                    fixture = dict(platform=platform, mode="release", case="complete",
                                   control=control, system_links=libraries[platform])
                    run_lua51(self.library, f"local fixture = {lua_literal(fixture)}\n{self.program}")

    def test_actual_registrar_callbacks_and_complete_observation_handoff(self):
        self.exercise("complete", "configure_refusal")

    def test_rejects_wrong_verified_providers_and_incomplete_callbacks(self):
        self.exercise("copied_plan", "wrong_verification_id", "missing_header_owner", "wrong_provider",
                      "extra_provider", "provider_order", "partial", "missing_callback", "duplicate_callback",
                      "reordered_callback", "header_callback", "extra_callback", "wrong_callback_id",
                      "wrong_callback_type", "returned_order", "late_preflight")

    def test_refuses_independent_observation_and_command_faults(self):
        self.exercise("wrong_capture_id", "copied_capture_plan", "empty_observation", "missing_target",
                      "extra_target", "reordered_targets", "missing_observation", "duplicate_observation",
                      "wrong_output", "surplus_source", "changed_setting", "changed_source", "observer_error",
                      "checker_error")

    def test_refuses_malformed_projected_records(self):
        self.exercise("unknown_projected_field", "extra_projected_record", "active_projected_status",
                      "missing_projected_status", "projected_hole", "reordered_projected_records",
                      "duplicate_projected_source")

    def test_same_count_vendor_input_edge_changes_declaration(self):
        self.exercise("vendor_edge")


if __name__ == "__main__":
    unittest.main()
