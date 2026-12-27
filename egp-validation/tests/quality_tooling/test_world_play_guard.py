"""Portable source controls for the standalone guarded Play witness."""

from itertools import permutations
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
PROOF = ROOT / "egp-validation/world-play-guard-proof"
PROVIDER = ROOT / "egp-engine/core/egp_world/bridge/provider"


def check(text, *parts):
    offset=0
    for part in parts:
        pos=text.find(part,offset)
        if pos < 0:
            raise AssertionError(f'Missing ordered source check: {part}')
        offset=pos+len(part)


def section(text,start,end):
    a=text.index(start)
    return text[a:text.index(end,a+len(start))]


def verify_setup(text):
    check(text, "auto editor = fixture::make_editor();", "auto peer = fixture::make_editor();",
          "auto owner = EditorPlayOwner::acquire(*editor);", "auto foreign = EditorPlayOwner::acquire(*peer);",
          "EditorPlayOwner::acquire(*editor) || editor->start_play()",
          "start(original, assigned()) != Status::Refused",
          "nested::unassigned, 19", "!= Status::Refused",
          "retry_matching(q, p, input)", "!first_tick(p, old)", "p.stop_selected(id)",
          "DetachReceipt receipt;", "nested::actor, 19, receipt",
          "launch(q, input) != Status::Refused || receipt.armed() || p.selected_id() || q.selected_id()",
          "!history.unchanged() || !other.unchanged() || launch(p, input) != Status::Ok",
          "!receipt.armed() || receipt.consumed()", "\n\t}\n\tconst auto command_id",
          "!detached_tick(p) || receipt.emissions() != 1",
          "p.stop_selected(command_id) != Status::Ok || receipt.emissions() != 1",
          "p.start_play() != Status::Ok", "editor->stop_play(epoch)", "current() != Status::Refused",
          "p.stop_play(epoch)", "!pick(*editor) || current() != Status::Ok",
          "replace_and_close(p, old, id, fresh)", "current() == Status::Closed",
          "!mixed_play::run(old, fresh) || !mixed_play::retained(old, fresh)",
          'std::fputs("mixed_play_guard FAIL\\n", stderr);', "return 1;",
          'std::puts("mixed_play_guard PASS");', "return 0;")


def verify_observer(text):
    check(text, "return begin_editor_launch(commands, input, 0);",
          "&foreign == &matching || launch(foreign, input) != Status::Refused",
          "foreign.selected_id() || matching.selected_id() || foreign.play_epoch() || matching.play_epoch()",
          "launch(matching, input) == Status::Ok && matching.selected_id() && !foreign.selected_id()")
    detach=section(text,"bool detached_tick(","static bool exact(")
    check(detach, "p.observe(info) != Status::NoSample",
          "p.outer_update_us(16667) != Status::Ok", "p.observe(info) != Status::Ok",
          "info.live.completed != 1 || info.key.completed != 1 || info.key.update_id != 1",
          "info.record_count != 3 || info.event_count != 4",
          "p.redraw(info.key, rows, 3, events, 4) != Status::Ok",
          "rows[0].id == 19 && !rows[0].parent && rows[0].x == 2 && rows[0].y == 9 && rows[0].z == 0",
          "events[3].id == 19 && !events[3].parent && events[3].kind == 2")
    check(text, "{ 19, 83, 0, 6, 0 }", "{ { 71, 0, 1 }, { 83, 71, 1 }, { 19, 83, 1 } }",
          "info.event_count != 3", "p.redraw(copy.key, copy.rows, 3, copy.events, 3) == Status::Ok && exact(copy)",
          "p.stop_selected(retired) != Status::Refused", "p.redraw(old.key", "!= Status::Stale || !untouched()",
          "p.shutdown();\n\tp.shutdown();")


def verify_bridge(text):
    check(text, "&commands != &input.owner_.commands()", "return Status::Refused;",
          "if (input.detach_)", "return input.owner_.start_selected(input.revision_, input.assigned_, origin_us, *input.detach_);",
          "return input.owner_.start_selected(input.revision_, input.assigned_, origin_us);")


def verify_owner(text):
    check(text, "Port port;", "PlayOwner owner;", "editor.play_bound = true;",
          "if (editor.play_bound || editor.playing())", "return {};",
          "new (std::nothrow) EditorPlayOwner(editor)", "EditorPlayOwner(const EditorPlayOwner &) = delete;",
          "EditorPlayOwner(EditorPlayOwner &&) = delete;", "launch(expected_revision, assigned, origin_us, nullptr)",
          "launch(expected_revision, assigned, origin_us, &detach)", "DetachReceipt staged;",
          "if (detach && detach->receipt.armed())", "detach ? &staged : nullptr",
          "if (result == Status::Ok && detach)", "detach->receipt.count = std::move(staged.count)")


def verify_emission(text):
    check(text, "if (receipt) {", "receipt->armed()", "row == data->scene.end() || !row->parent",
          "Commands pending{ Reparent{ actor_id, 0, Preserve::World } };",
          "result.swap(pending);", "*emitted += result.size();", "return result;",
          "host.start_cooked(*product, std::move(config))", "receipt->count = std::move(emitted);")


SOURCE_CHECKS = (
    (PROOF / "provider/setup.cpp",verify_setup,[
        "EditorPlayOwner::acquire(*editor) || editor->start_play()", "retry_matching(q, p, input)",
        "launch(q, input) != Status::Refused || receipt.armed()", "launch(p, input) != Status::Ok",
        "!receipt.armed() || receipt.consumed()", "p.stop_selected(command_id) != Status::Ok || receipt.emissions() != 1",
        "editor->stop_play(epoch)", "std::puts(\"mixed_play_guard PASS\");"]),
    (PROOF / "caller/observer.cpp",verify_observer,[
        "foreign.play_epoch() || matching.play_epoch()", "info.live.completed != 1 || info.key.completed != 1",
        "info.record_count != 3 || info.event_count != 4", "events[3].kind == 2", "info.event_count != 3",
        "p.shutdown();\n\tp.shutdown();"]),
    (PROVIDER / "editor_mixed.cpp",verify_bridge,[
        "&commands != &input.owner_.commands()", "if (input.detach_)",
        "return input.owner_.start_selected(input.revision_, input.assigned_, origin_us);"]),
    (PROVIDER / "editor_play_owner.h",verify_owner,[
        "editor.play_bound || editor.playing()", "detach ? &staged : nullptr", "result == Status::Ok && detach"]),
    (PROVIDER / "session_bridge.cpp",verify_emission,[
        "Preserve::World", "result.swap(pending);", "*emitted += result.size();", "receipt->count = std::move(emitted);"]),
)


def event_line(index, actor, parent, kind):
    tag = f"events[{index}]"
    parent_check = f"{tag}.parent == {parent}" if parent else f"!{tag}.parent"
    return f"{tag}.id == {actor} && {parent_check} && {tag}.kind == {kind}"

CREATED = tuple(event_line(i, *row) for i, row in enumerate(((71, 0, 1), (83, 71, 1), (19, 83, 1))))
REPARENTED = event_line(3, 19, 0, 2)

def require_events(body):
    expression = body.split("return rows[0]", 1)[1].split(";", 1)[0]
    first, events = expression.split("events[0].id", 1)
    if "||" in first or not first.rstrip().endswith("&&"):
        raise AssertionError("Detach observation must require the event sequence")
    actual = re.sub(r"\s+", "", "events[0].id" + events)
    expected = re.sub(r"\s+", "", " && ".join((*CREATED, REPARENTED)))
    if actual != expected:
        raise AssertionError("Detach event identities or order differ")
    if re.search(r"\|\||\?", expression):
        raise AssertionError("Detach observation makes an event optional")


class WorldPlayGuardTests(unittest.TestCase):
    def test_guard_ownership_dispatch_receipt_and_observation(self):
        for path, verify, omissions in SOURCE_CHECKS:
            source = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                verify(source)
            for omission in omissions:
                with self.subTest(path=path.name, omission=omission):
                    self.assertEqual(source.count(omission), 1)
                    with self.assertRaises(AssertionError):
                        verify(source.replace(omission, "", 1))

    def test_detach_requires_every_ordered_event(self):
        source = (PROOF / "caller/observer.cpp").read_text(encoding="utf-8")
        detach = section(source, "bool detached_tick(", "static bool exact(")
        require_events(detach)
        for index, line in enumerate(CREATED):
            self.reject_event_edit(detach, "\t\t\t" + line + " &&\n", "")
            self.reject_event_edit(detach, line, CREATED[(index + 1) % len(CREATED)])
            for term in line.split(" && "):
                shortened = line.removesuffix(" && " + term) if line.endswith(term) else line.replace(term + " && ", "", 1)
                self.reject_event_edit(detach, line, shortened)
        ordered = "".join("\t\t\t" + line + " &&\n" for line in CREATED)
        for order in permutations(CREATED):
            if order != CREATED:
                swapped = "".join("\t\t\t" + line + " &&\n" for line in order)
                self.reject_event_edit(detach, ordered, swapped)
        self.reject_event_edit(detach, " &&\n\t\t\t" + REPARENTED, "")
        self.reject_event_edit(detach, ordered, "")

    def reject_event_edit(self, source, before, after):
        with self.subTest(before=before, after=after):
            self.assertEqual(source.count(before), 1)
            with self.assertRaises((AssertionError, ValueError)):
                require_events(source.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
