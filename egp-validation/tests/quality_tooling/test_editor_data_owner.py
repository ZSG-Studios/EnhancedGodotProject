"""Portable source controls for the private editor data owner."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
HEADER = "editor_data_owner.h"
SOURCE = "editor_data_owner.cpp"


class EditorDataOwnerTests(unittest.TestCase):
    def check(self, filename, verify, *mutations):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=filename, before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_header_exposes_only_opaque_owner_and_value_observation(self):
        def verify(source):
            self.assertEqual(re.findall(r'#include([<"][^>"]+[>"])', source), ["<cstdint>"])
            self.assertEqual(body(source, "struct EditorDataObservation"), compact("""
                EditorDataStatus status = EditorDataStatus::Refused;
                std::uint32_t acquisitions = 0;
                std::uint32_t releases = 0;
                std::uint32_t size = 0;
                char bytes[512]{};
            """))
            self.assertEqual(body(source, "class EditorDataOwner"), compact("""
                struct Impl;
                Impl *impl = nullptr;
                EditorDataStatus phase = EditorDataStatus::Refused;
                std::uint32_t acquisitions = 0;
                std::uint32_t releases = 0;
                bool attempted = false;
            public:
                EditorDataOwner() noexcept = default;
                ~EditorDataOwner() noexcept;
                EditorDataOwner(const EditorDataOwner &) = delete;
                EditorDataOwner &operator=(const EditorDataOwner &) = delete;
                [[nodiscard]] EditorDataStatus start() noexcept;
                [[nodiscard]] EditorDataStatus finish(EditorDataDecision decision) noexcept;
                [[nodiscard]] EditorDataObservation observe() const noexcept;
                void stop() noexcept;
            """))

        self.check(HEADER, verify,
                   ("#include <cstdint>", "#include <cstdint>\n#include <string>"),
                   ("struct Impl;", "struct Impl { std::string document; };"),
                   ("EditorDataOwner() noexcept = default;", "EditorDataOwner() noexcept : impl(new Impl) {}"),
                   ("EditorDataOwner(const EditorDataOwner &) = delete;",
                    "EditorDataOwner(const EditorDataOwner &) = default;"),
                   ("EditorDataObservation observe() const noexcept;",
                    "const EditorDataObservation &observe() const noexcept;"),
                   ("void stop() noexcept;", "void stop();"),
                   ("char bytes[512]{};", "const char *bytes = nullptr;"))

    def test_typed_lifecycle_acquires_only_a_bounded_successful_document(self):
        def verify(source):
            self.assertIn(compact("documents::AuthoringImage builtin_document() {"), source)
            self.assertEqual(body(source, "struct EditorDataOwner::Impl"), compact("""
                std::optional<std::string> document;
                Lifecycle lifecycle;
                explicit Impl(EditorDataOwner &owner) :
                    lifecycle(std::vector<Lifecycle::Service>{{"egp_data", {}, [this,&owner] {
                        auto text = write_authoring_json(builtin_document());
                        if (!text || text->empty() || text->size() > sizeof(EditorDataObservation::bytes)) {
                            return false;
                        }
                        document.emplace(std::move(*text));
                        ++owner.acquisitions;
                        return true;
                    }, [this,&owner]() noexcept {
                        document.reset();
                        ++owner.releases;
                    }}}) {}
            """))

        self.check(SOURCE, verify,
                   ("write_authoring_json(builtin_document())", "std::optional<std::string>{\"{}\"}"),
                   ("if (!text || text->empty() || text->size() > sizeof(EditorDataObservation::bytes))",
                    "if (!text)"),
                   ("text->size() > sizeof(EditorDataObservation::bytes)", "text->size() >= sizeof(EditorDataObservation::bytes)"),
                   ("document.emplace(std::move(*text)); ++owner.acquisitions;",
                    "++owner.acquisitions; document.emplace(std::move(*text));"),
                   ("++owner.acquisitions;", ""),
                   ("document.reset(); ++owner.releases;", "++owner.releases;"),
                   ("++owner.releases;", ""),
                   ("[this,&owner]() noexcept", "[this,&owner]()"))

    def test_start_and_finish_enforce_one_attempt_and_explicit_publication(self):
        def verify(source):
            self.assertEqual(body(source, "EditorDataOwner::start("), compact("""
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
            self.assertEqual(body(source, "EditorDataOwner::finish("), compact("""
                if (phase != EditorDataStatus::Acquired) { return EditorDataStatus::Refused; }
                if (decision != EditorDataDecision::Publish) {
                    stop();
                    return EditorDataStatus::Failed;
                }
                phase = EditorDataStatus::Ready;
                return phase;
            """))

        self.check(SOURCE, verify,
                   ("if (attempted) { return EditorDataStatus::Refused; }", ""),
                   ("new (std::nothrow) Impl(*this)", "new Impl(*this)"),
                   ("impl && impl->lifecycle.start()", "impl"),
                   ("phase = EditorDataStatus::Acquired;", "phase = EditorDataStatus::Ready;"),
                   ("catch (...) {}", "catch (...) { return EditorDataStatus::Failed; }"),
                   ("if (phase != EditorDataStatus::Acquired) { return EditorDataStatus::Refused; }", ""),
                   ("decision != EditorDataDecision::Publish", "decision == EditorDataDecision::Publish"),
                   ("stop(); return EditorDataStatus::Failed; } phase = EditorDataStatus::Ready;",
                    "return EditorDataStatus::Failed; } phase = EditorDataStatus::Ready;"))

    def test_observe_copies_measured_bytes_and_stop_releases_exactly_once(self):
        def verify(source):
            self.assertEqual(body(source, "EditorDataOwner::observe() const noexcept"), compact("""
                EditorDataObservation result;
                result.acquisitions = acquisitions;
                result.releases = releases;
                if (phase == EditorDataStatus::Ready) {
                    const auto &text = *impl->document;
                    result.size = static_cast<std::uint32_t>(text.size());
                    std::memcpy(result.bytes,text.data(),text.size());
                    result.status = phase;
                }
                return result;
            """))
            self.assertEqual(body(source, "EditorDataOwner::~EditorDataOwner() noexcept"), compact("stop();"))
            self.assertEqual(body(source, "EditorDataOwner::stop() noexcept"), compact("""
                attempted = true;
                phase = EditorDataStatus::Refused;
                if (impl) {
                    impl->lifecycle.stop();
                    delete impl;
                    impl = nullptr;
                }
            """))

        self.check(SOURCE, verify,
                   ("result.acquisitions = acquisitions;", "result.acquisitions = 1;"),
                   ("result.releases = releases;", "result.releases = acquisitions;"),
                   ("if (phase == EditorDataStatus::Ready)", "if (phase == EditorDataStatus::Acquired)"),
                   ("static_cast<std::uint32_t>(text.size())", "432"),
                   ("std::memcpy(result.bytes,text.data(),text.size());",
                    "std::memcpy(result.bytes,text.data(),sizeof(result.bytes));"),
                   ("EditorDataOwner::~EditorDataOwner() noexcept { stop(); }",
                    "EditorDataOwner::~EditorDataOwner() noexcept {}"),
                   ("attempted = true; phase = EditorDataStatus::Refused;",
                    "attempted = false; phase = EditorDataStatus::Refused;"),
                   ("impl->lifecycle.stop(); delete impl; impl = nullptr;",
                    "impl->lifecycle.stop(); delete impl;"),
                   ("phase = EditorDataStatus::Refused; if (impl) { impl->lifecycle.stop();",
                    "if (impl) { impl->lifecycle.stop(); phase = EditorDataStatus::Refused;"))

    def test_lifecycle_contains_initializer_exception_and_releases_completed_services(self):
        def verify(source):
            require_order(body(source, "bool Lifecycle::start()"), """
                for (std::size_t index : order) {
                    if (!services[index].initialize()) { unwind(true); return false; }
                    ++completed;
                    if (stop_requested) { unwind(false); return false; }
                }
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                } catch (...) { unwind(true); return false; }
            """)
            require_order(body(source, "void Lifecycle::unwind(bool failed) noexcept"), """
                while (completed != 0) {
                    const std::size_t index = order[--completed];
                    #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                    try {
                    #endif
                        services[index].shutdown();
                    #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                    } catch (...) { failed = true; }
                    #endif
                }
                current = failed ? State::Failed : State::Stopped;
            """)

        self.check("lifecycle.cpp", verify,
                   ("if (!services[index].initialize()) { unwind(true); return false; } ++completed;",
                    "++completed; if (!services[index].initialize()) { unwind(true); return false; }"),
                   ("catch (...) { unwind(true); return false; }", "catch (...) { return false; }"),
                   ("order[--completed]", "order[completed--]"),
                   ("catch (...) { failed = true; }", "catch (...) { return; }"))


if __name__ == "__main__":
    unittest.main()
