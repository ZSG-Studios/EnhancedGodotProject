"""Check the order of mutations made by actual native object configure closures."""

import unittest

import test_native_object_registrar as registrar_fixture


class NativeObjectApplyOrderTests(unittest.TestCase):
    def test_configures_every_owner_before_adding_sources(self):
        fixture = registrar_fixture.NativeObjectRegistrarTests(
            "test_actual_registrar_callbacks_and_complete_observation_handoff"
        )
        fixture.setUpClass()
        fixture.program = registrar_fixture.replace_once(
            fixture.program, "    configure(target)\n    local prior", """
    local pending
    local add, set, data_set, fileconfig_set = target.add, target.set, target.data_set, target.fileconfig_set
    function target:add(key, ...)
        if key == "files" then
            assert(not pending, owner .. " advanced before configuring the preceding file")
            assert(self.sets.policy and self.sets.languages and self.sets.symbols and self.sets.optimize
                and self.adds.includedirs and self.adds.defines and self.tags["egp.warnings.applied"],
                owner .. " began adding files before target preconfiguration")
            assert((self.sets.runtimes ~= nil) == windows, owner .. " has the wrong runtime preconfiguration")
            pending = relative(select(1, ...), "/fixture")
        else
            assert(#self.files == 0, owner .. " added target settings after starting source registration")
        end
        return add(self, key, ...)
    end
    function target:set(...)
        assert(#self.files == 0, owner .. " changed target settings after starting source registration")
        return set(self, ...)
    end
    function target:data_set(...)
        assert(#self.files == 0, owner .. " marked configuration after starting source registration")
        return data_set(self, ...)
    end
    function target:fileconfig_set(file, options)
        assert(pending == file and options.always_added, owner .. " configured the wrong file slot")
        pending = nil
        return fileconfig_set(self, file, options)
    end
    configure(target)
    assert(not pending and #target.files > 0, owner .. " left an incomplete source registration")
    local prior""",
        )
        for platform, links in (
            ("linux", ["pthread", "dl", "rt", "m"]),
            ("windows", ["kernel32", "user32", "gdi32", "shell32", "ws2_32", "dwrite", "dxgi"]),
        ):
            with self.subTest(platform=platform):
                values = dict(platform=platform, mode="release", case="complete",
                              control="complete", system_links=links)
                registrar_fixture.run_lua51(
                    fixture.library,
                    f"local fixture = {registrar_fixture.lua_literal(values)}\n{fixture.program}",
                )
