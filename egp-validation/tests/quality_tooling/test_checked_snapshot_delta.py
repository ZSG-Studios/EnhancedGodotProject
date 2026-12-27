"""Portable source checks for checked snapshot deltas and presentation."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
CAPABILITY = "#if defined(__cpp_exceptions) || defined(_CPPUNWIND)"
GATE = re.compile(rf"^{re.escape(CAPABILITY)}\n(.*?)^#endif$", re.MULTILINE | re.DOTALL)
PARAMETERS = "const Snapshot &before, std::uint64_t before_epoch, const Snapshot &after, std::uint64_t after_epoch"
CHECKED = f"std::optional<ChangeSet> try_diff_snapshots({PARAMETERS})"
LEGACY = f"ChangeSet diff_snapshots({PARAMETERS})"
CALL = "checked_diff(before, before_epoch, after, after_epoch, error)"


class CheckedSnapshotDeltaTests(unittest.TestCase):
    def check(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = source.replace(before, after, 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_legacy_api_and_throws_exist_only_with_compiler_exception_support(self):
        header = (WORLD / "change_set.h").read_text(encoding="utf-8")
        implementation = (WORLD / "change_set.cpp").read_text(encoding="utf-8")

        def verify(source, expected_regions, legacy_signature):
            guarded = GATE.findall(source)
            self.assertEqual(len(guarded), expected_regions)
            self.assertIn(compact(legacy_signature), compact(guarded[-1]))
            projected, removed = GATE.subn("", source)
            self.assertEqual(removed, expected_regions)
            self.assertNotRegex(projected, r"(?m)^\s*#\s*(?:if|else|elif|endif)\b")
            self.assertNotRegex(compact(projected), r"(?<!try_)diff_snapshots\(")
            self.assertNotIn("throw", compact(projected))
            self.assertNotIn("<stdexcept>", compact(projected))
            self.assertIn(compact(CHECKED), compact(projected))
            if expected_regions == 2:
                self.assertEqual(compact(guarded[0]), compact("#include <stdexcept>"))
                self.assertEqual(body(compact(guarded[1]), LEGACY), compact(f"""
                    SnapshotError error;
                    auto result = {CALL};
                    if (!result) {{
                        throw std::invalid_argument(error == SnapshotError::InvalidId ?
                                "Invalid World snapshot ID" : "Incomplete or cyclic World snapshot");
                    }}
                    return std::move(*result);
                """))

        self.check(header, lambda source: verify(source, 1, LEGACY),
                   (CAPABILITY, "#if defined(__cpp_exceptions)"),
                   (CAPABILITY, "#if defined(__cpp_exceptions) && defined(_CPPUNWIND)"),
                   ("#endif", "#endif\nChangeSet diff_snapshots();"))
        self.check(implementation, lambda source: verify(source, 2, LEGACY),
                   (f"{CAPABILITY}\n#include <stdexcept>\n#endif", "#include <stdexcept>"),
                   (f"{CAPABILITY}\nChangeSet diff_snapshots(", "#if 1\nChangeSet diff_snapshots("),
                   ("return std::move(*result);", "return ChangeSet{};"),
                   ('"Invalid World snapshot ID"', '"Incomplete or cyclic World snapshot"'),
                   ('"Incomplete or cyclic World snapshot"', '"Invalid World snapshot ID"'),
                   ("error == SnapshotError::InvalidId", "error == SnapshotError::InvalidHierarchy"),
                   ('#include "query.h"', '#include "query.h"\nvoid unguarded() { throw 1; }'))

    def test_checked_validation_preserves_category_and_first_endpoint_priority(self):
        def verify(source):
            self.assertEqual(body(source, "SnapshotError world_positions("), compact("""
                std::unordered_map<StableId, std::size_t> indices;
                indices.reserve(rows.size());
                for (std::size_t i = 0; i < rows.size(); ++i) {
                    if (!rows[i].id || !indices.emplace(rows[i].id, i).second) {
                        return SnapshotError::InvalidId;
                    }
                }
                positions.resize(rows.size());
                std::vector<bool> resolved(rows.size());
                std::vector<std::size_t> path;
                for (std::size_t i = 0; i < rows.size(); ++i) {
                    std::size_t node = i;
                    while (!resolved[node]) {
                        const Record &row = rows[node];
                        if (!row.parent) {
                            positions[node] = row.local;
                            resolved[node] = true;
                            break;
                        }
                        const auto parent = indices.find(row.parent);
                        if (parent == indices.end() || path.size() == rows.size()) {
                            return SnapshotError::InvalidHierarchy;
                        }
                        path.push_back(node);
                        node = parent->second;
                    }
                    Vec3 origin = positions[node];
                    while (!path.empty()) {
                        node = path.back();
                        path.pop_back();
                        const Vec3 local = rows[node].local;
                        origin = { origin.x + local.x, origin.y + local.y, origin.z + local.z };
                        positions[node] = origin;
                        resolved[node] = true;
                    }
                }
                return SnapshotError::None;
            """))
            merge = body(source, "std::optional<ChangeSet> checked_diff(")
            self.assertTrue(merge.startswith(compact("""
                const SnapshotQuery previous(before);
                std::vector<Vec3> old_positions;
                error = world_positions(previous, old_positions);
                if (error != SnapshotError::None) { return std::nullopt; }
                const SnapshotQuery current(after);
                std::vector<Vec3> new_positions;
                error = world_positions(current, new_positions);
                if (error != SnapshotError::None) { return std::nullopt; }
                ChangeSet result{ before_epoch, after_epoch, {} };
            """)))
            self.assertEqual(merge.count("world_positions("), 2)
            self.assertEqual(body(source, CHECKED), compact(f"SnapshotError error; return {CALL};"))

        self.check_compact("change_set.cpp", verify,
                           ("!rows[i].id ||", ""),
                           ("|| !indices.emplace(rows[i].id, i).second", ""),
                           ("return SnapshotError::InvalidId;", "return SnapshotError::InvalidHierarchy;"),
                           ("parent == indices.end() ||", ""),
                           ("|| path.size() == rows.size()", ""),
                           ("return SnapshotError::InvalidHierarchy;", "return SnapshotError::InvalidId;"),
                           ("world_positions(previous, old_positions)", "world_positions(current, new_positions)"),
                           ("error = world_positions(previous, old_positions); if (error != SnapshotError::None)",
                            "error = world_positions(previous, old_positions); if (false)"),
                           ("error = world_positions(current, new_positions); if (error != SnapshotError::None)",
                            "error = world_positions(current, new_positions); if (false)"),
                           ("return std::nullopt; } const SnapshotQuery current(after);",
                            "return ChangeSet{}; } const SnapshotQuery current(after);"),
                           (f"return {CALL};", "return ChangeSet{};"),
                           (f"return {CALL};", f"{CALL}; return {CALL};"))

    def check_compact(self, name, verify, *mutations):
        source = compact((WORLD / name).read_text(encoding="utf-8"))
        self.check(source, verify, *((compact(old), compact(new)) for old, new in mutations))

    def test_valid_merge_preserves_order_inherited_pose_and_epoch_reset(self):
        def verify(source):
            merge = body(source, "std::optional<ChangeSet> checked_diff(")
            self.assertEqual(merge[merge.index("ChangeSetresult"):], compact("""
                ChangeSet result{ before_epoch, after_epoch, {} };
                std::size_t i = 0;
                std::size_t j = 0;
                while (i < previous.size() || j < current.size()) {
                    if (j == current.size() || (i < previous.size() && previous[i].id < current[j].id)) {
                        result.changes.push_back({ previous[i].id, PresentationPose{ previous[i], old_positions[i] }, std::nullopt });
                        ++i;
                    } else if (i == previous.size() || current[j].id < previous[i].id) {
                        result.changes.push_back({ current[j].id, std::nullopt, PresentationPose{ current[j], new_positions[j] } });
                        ++j;
                    } else {
                        if (result.reset() || previous[i] != current[j] || old_positions[i] != new_positions[j]) {
                            result.changes.push_back({ current[j].id, PresentationPose{ previous[i], old_positions[i] },
                                    PresentationPose{ current[j], new_positions[j] } });
                        }
                        ++i;
                        ++j;
                    }
                }
                return result;
            """))

        self.check_compact("change_set.cpp", verify,
                           ("before_epoch, after_epoch, {}", "after_epoch, before_epoch, {}"),
                           ("previous[i].id < current[j].id", "previous[i].id > current[j].id"),
                           ("result.reset() ||", ""),
                           ("|| old_positions[i] != new_positions[j]", ""),
                           ("return result;", "return result.changes.empty() ? std::nullopt : std::optional{result};"))

    def test_presentation_rejects_invalid_delta_before_publishing_frame(self):
        def verify(source):
            extraction = body(source, "extract_presentation(")
            self.assertEqual(extraction.count("try_diff_snapshots("), 1)
            self.assertNotRegex(extraction, r"(?<!try_)diff_snapshots\(")
            self.assertTrue(extraction.endswith(compact("""
                TransformView transforms;
                if (previous && !compose_endpoint(*previous, transforms)) { return nullptr; }
                if (!compose_endpoint(current, transforms)) { return nullptr; }
                if (alpha < 1 && !sample(*previous, current, alpha, transforms)) { return nullptr; }
                const Snapshot empty;
                auto delta = try_diff_snapshots(previous ? previous->records : empty, previous ? previous->epoch : 0,
                        current.records, current.epoch);
                if (!delta) { return nullptr; }
                return std::make_shared<const PresentationFrame>(PresentationFrame{
                        current.epoch, current.tick, alpha, std::move(*delta), std::move(transforms) });
            """)))

        self.check_compact("presentation.cpp", verify,
                           ("try_diff_snapshots(", "diff_snapshots("),
                           ("if (!delta) { return nullptr; }", ""),
                           ("if (!delta) { return nullptr; }", "if (!delta) { delta = ChangeSet{}; }"),
                           ("previous ? previous->epoch : 0", "current.epoch"),
                           ("std::move(*delta)", "ChangeSet{}"),
                           ("if (!compose_endpoint(current, transforms)) { return nullptr; }", ""))


if __name__ == "__main__":
    unittest.main()
