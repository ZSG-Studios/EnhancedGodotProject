"""Source controls for the second-cut editor data refusal fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


SOURCE = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/editor_data_owner.cpp"
MACRO = "EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"
BINDINGS = '\timage.bindings = { { { instance, {}, player }, 19 }, { { instance, {}, root }, 71 } };'
GUARD = f"#if defined({MACRO})\n\timage.version = 2;\n#endif"
RETURN = "\treturn image;"
WRITER = "auto text = write_authoring_json(builtin_document());"


class EditorDataRefusalOwnerTests(unittest.TestCase):
    def assert_refusal_owner(self, source):
        self.assertEqual(len(re.findall(rf"\b{MACRO}\b", source)), 1, "expected one refusal macro")
        self.assertIn(f"{BINDINGS}\n{GUARD}\n{RETURN}", source,
                      "expected the guard on separate lines before the unconditional image return")
        tokens = compact(source)
        self.assertEqual(body(tokens, "documents::AuthoringImage builtin_document()"), compact(f"""
            using namespace documents;
            const Pin pin{{ Doc{{ 31 }}, 4 }};
            const Instance instance{{ 9 }};
            const Object root{{ 40 }}, player{{ 7 }};
            AuthoringImage image;
            image.scene = Scene{{ pin, instance, {{ {{ pin, {{
                {{ root, {{}}, {{ 2, 0, 0 }}, "Game" }},
                {{ player, root, {{ 0, 3, 0 }}, "Player" }},
            }}, {{}} }} }} }};
            image.revision = 1;
            image.high_water = 100;
            {BINDINGS}
            {GUARD}
            {RETURN}
        """))
        self.assertEqual(body(tokens, "struct EditorDataOwner::Impl"), compact("""
            std::optional<std::string> document;
            Lifecycle lifecycle;
            explicit Impl(EditorDataOwner &owner) :
                lifecycle(std::vector<Lifecycle::Service>{ { "egp_data", {}, [this, &owner] {
                    auto text = write_authoring_json(builtin_document());
                    if (!text || text->empty() || text->size() > sizeof(EditorDataObservation::bytes)) {
                        return false;
                    }
                    document.emplace(std::move(*text));
                    ++owner.acquisitions;
                    return true;
                }, [this, &owner]() noexcept {
                    document.reset();
                    ++owner.releases;
                } } }) {}
        """))
        self.assertEqual(body(tokens, "EditorDataOwner::start("), compact("""
            if (attempted) { return EditorDataStatus::Refused; }
            attempted = true;
            #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            try {
            #endif
                impl = new (std::nothrow) Impl(*this);
                if (impl && impl->lifecycle.start()) {
                    phase = EditorDataStatus::Acquired;
                    return phase;
                }
            #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            } catch (...) {}
            #endif
            stop();
            return EditorDataStatus::Failed;
        """))

    def test_live_owner_requires_the_exact_guard(self):
        self.assert_refusal_owner(SOURCE.read_text(encoding="utf-8"))

    def test_planned_guard_rejects_alternate_refusal_paths(self):
        source = SOURCE.read_text(encoding="utf-8")
        original = source.replace(f"{GUARD}\n", "", 1)
        insertion = f"{BINDINGS}\n{RETURN}"
        self.assertEqual(original.count(insertion), 1)
        planned = original.replace(insertion, f"{BINDINGS}\n{GUARD}\n{RETURN}", 1)
        self.assert_refusal_owner(planned)
        with self.assertRaisesRegex(AssertionError, "expected one refusal macro"):
            self.assert_refusal_owner(original)

        for before, after in (
            (GUARD, GUARD.replace(MACRO, "EGP_TEST_EDITOR_DATA_WRONG_MACRO")),
            (GUARD, GUARD.replace("#if defined", "#if !defined")),
            (GUARD, "\timage.version = 2;"),
            (GUARD, GUARD.replace("\timage.version = 2;\n", "")),
            (GUARD, GUARD.replace("image.version = 2;", "image.version = 1;")),
            (GUARD, GUARD.replace("image.version", "image.revision")),
            (GUARD, GUARD.replace("\n", " ", 1)),
            (f"{BINDINGS}\n{GUARD}", f"{GUARD}\n{BINDINGS}"),
            (f"{GUARD}\n{RETURN}", f"{RETURN}\n{GUARD}"),
            (GUARD, GUARD.replace("image.version = 2;", "image.version = 2; image.scene.roles.emplace();")),
            (GUARD, GUARD.replace("#endif", "#else\n\timage.version = 2;\n#endif")),
            (WRITER, "auto text = std::optional<std::string>{};"),
            (WRITER, f"return false; {WRITER}"),
            (WRITER, f"#if defined({MACRO})\nreturn false;\n#else\n{WRITER}\n#endif"),
            ("impl && impl->lifecycle.start()", "impl && false"),
        ):
            with self.subTest(mutation=after):
                self.assertEqual(planned.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    self.assert_refusal_owner(planned.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
