"""Source controls for the trusted C++ shadow write fixture, without executing it."""

from pathlib import Path
import re
import unittest


RENDERING = Path(__file__).resolve().parents[1] / "rendering"
TRACE = RENDERING / "forward_shadow_writes.h"
CASES = RENDERING / "forward_shadow_writes_cases.h"
QUOTED = r""" "(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""".lstrip()


def compact(text):
    # Preserve quoted labels, while preventing commented code from satisfying a check.
    tokens = QUOTED + r"|//[^\n]*|/\*[\s\S]*?\*/"
    uncommented = re.sub(tokens, lambda m: "" if m[0].startswith(("//", "/*")) else m[0], text)
    return re.sub(r"\s+", "", uncommented)


def body(source, signature):
    """Extract a named definition from these headers, accounting for nested blocks."""
    start = source.find(compact(signature))
    if start < 0:
        raise AssertionError(f"missing definition: {signature}")
    start = source.index("{", start + len(compact(signature)))
    depth = 1
    for match in re.finditer(QUOTED + r"|[{}]", source[start + 1:]):
        depth += int(match[0] == "{") - int(match[0] == "}")
        if not depth:
            return source[start + 1:start + 1 + match.start()]
    raise AssertionError(f"unclosed definition: {signature}")


def require_order(source, *fragments):
    cursor = 0
    for fragment in fragments:
        needle = compact(fragment)
        position = source.find(needle, cursor)
        if position == -1:
            raise AssertionError(f"missing or out of order: {fragment}")
        cursor = position + len(needle)


def check_trace(text):
    source = compact(text)
    transitions = (
        ("bool arm(const Request &request)", "idle", "armed", "!request.target || !request.color_texture || !request.final_framebuffer"),
        ("bool begin(const Pass &pass)", "armed", "drawing", "pass.request != active.request || !pass.viewport_pass || pass.view != 0"),
        ("bool depth_write(const Writer &writer)", "drawing", "depth", "!writer_matches(writer, Aspect::depth, Operation::depth_geometry)"),
        ("bool dispatch(const Dispatch &sample)", "depth", "sampled", "sample.writer != writer || sample.sampled != writer.output",
         "!sample.output_buffer || !follows(sample.command, writer.command)"),
        ("bool depth_copy(const DepthCopy &copy)", "sampled", "queued", "copy.dispatch != sample || copy.source_buffer != sample.output_buffer",
         "!copy.download || !follows(copy.command, sample.command)"),
        ("bool color_write(const Writer &writer)", "queued", "color", "!writer_matches(writer, Aspect::color, Operation::final_tonemap)",
         "writer.framebuffer != active.request.final_framebuffer || !follows(writer.command, trace.depth.command)",
         "writer.output.attachment == depth.attachment || writer.output.backing == depth.backing"),
        ("bool seal(const Pass &pass)", "color", "sealed", "pass != active"),
        ("bool color_copy(const ColorCopy &copy)", "sealed", "copied", "copy.writer != writer || copy.source != writer.output",
         "copy.color_texture != active.request.color_texture || !copy.download",
         "copy.download == trace.depth.download || !follows(copy.command, writer.command)"),
    )
    writes = {
        "depth": "trace.depth.dispatch.writer = writer;",
        "sampled": "trace.depth.dispatch = sample;",
        "queued": "trace.depth = copy;",
        "color": "trace.color.writer = writer;",
        "copied": "trace.color = copy;",
    }
    for signature, before, after, *guards in transitions:
        operation = body(source, signature)
        require_order(operation, f"if (stage != Stage::{before}", *guards,
                      "return reject();", f"stage = Stage::{after};", "return true;")
        if after in writes:
            require_order(operation, "return reject();", writes[after], f"stage = Stage::{after};")

    require_order(body(source, "bool writer_matches("), "writer.pass == active", "writer.operation == operation",
                  "out.attachment && out.backing", "out.aspect == aspect && out.mip == 0 && out.layer == active.view")
    require_order(body(source, "bool follows("), "valid(next)", "next.epoch > prior.epoch",
                  "next.epoch == prior.epoch && next.index > prior.index")
    require_order(body(source, "bool complete_depth("), "stage < Stage::queued || stage > Stage::copied",
                  "depth_done || copy != trace.depth || size != bytes", "return reject();", "depth_done = true;")
    require_order(body(source, "bool complete_color("), "stage != Stage::copied",
                  "color_done || copy != trace.color || size != bytes", "return reject();", "color_done = true;")
    require_order(body(source, "std::optional<Lineage> take()"), "stage != Stage::copied || !depth_done || !color_done",
                  "invalidate();", "return std::nullopt;", "stage = Stage::taken;", "return trace;")
    require_order(body(source, "bool reject()"), "invalidate();", "return false;")
    require_order(body(source, "void invalidate()"), "stage = Stage::rejected;")


def check_cases(text):
    source = compact(text)
    require_order(body(source, "bool advance("), "record.arm(c.request)", "record.begin(c.pass)",
                  "record.depth_write(c.geometry)", "record.dispatch(c.sample)", "record.depth_copy(c.read_depth)",
                  "record.color_write(c.tonemap)", "record.seal(c.pass)", "record.color_copy(c.read_color)")
    complete = body(source, "bool complete(const Chain")
    require_order(complete, "advance(record, c, After::depth_copy)",
                  "delivery == DepthDelivery::queued && !record.complete_depth(c.read_depth, payload_size)",
                  "record.color_write(c.tonemap)", "record.seal(c.pass)", "record.color_copy(c.read_color)",
                  "delivery == DepthDelivery::during_readback && !record.complete_depth(c.read_depth, payload_size)",
                  "record.complete_color(c.read_color, payload_size)",
                  "delivery == DepthDelivery::after_color && !record.complete_depth(c.read_depth, payload_size)",
                  "const auto result = record.take();",
                  "result && !record.failed() && result->depth == c.read_depth && result->color == c.read_color",
                  "!record.take() && record.failed()")
    exercise = body(source, "bool exercise()")
    require_order(exercise, "complete(c, DepthDelivery::queued)", "complete(c, DepthDelivery::during_readback)",
                  "complete(c, DepthDelivery::after_color)",
                  "!advance(record, c, stop) || record.failed() || attempt(record) || !record.failed()",
                  "record.take() || record.arm(c.request) || !record.failed()",
                  "++later.viewport_pass;", "other_pass.pass = later;", "unknown.operation = Operation::unknown;",
                  'rejects(After::begin, "foreign pass", [&](auto &r) { return r.depth_write(other_pass); })',
                  'rejects(After::begin, "missing geometry", [&](auto &r) { return r.dispatch(c.sample); })',
                  'rejects(After::begin, "unknown operation", [&](auto &r) { return r.depth_write(unknown); })',
                  'rejects(After::geometry, "missing dispatch", [&](auto &r) { return r.depth_copy(c.read_depth); })',
                  "++(different.sampled.*member);",
                  'rejects_surface(&Surface::backing, "foreign backing")',
                  "alias.output.backing = c.depth.backing;",
                  'rejects(After::depth_copy, "missing tonemap", [&](auto &r) { return r.seal(c.pass); })',
                  'rejects(After::depth_copy, "backing alias", [&](auto &r) { return r.color_write(alias); })',
                  'rejects(After::seal, "wrong texture", [&](auto &r) { return r.color_copy(wrong_texture); })',
                  'rejects(After::seal, "stale color command", [&](auto &r) { return r.color_copy(stale); })',
                  'rejects(After::color_copy, "missing depth delivery"',
                  "!r.complete_color(c.read_color, payload_size) || r.failed() || r.take().has_value()")
    require_order(body(source, "bool run_forward_shadow_writes_cases()"),
                  "return egp::shadow::write_cases::exercise();")


class ForwardShadowWriteSourceTests(unittest.TestCase):
    def setUp(self):
        self.trace = TRACE.read_text(encoding="utf-8-sig")
        self.cases = CASES.read_text(encoding="utf-8-sig")

    def test_state_machine_and_identity_guards(self):
        check_trace(self.trace)

    def test_fixture_exercises_linked_transitions_and_single_use(self):
        check_cases(self.cases)

    def test_source_checks_reject_weakened_guards(self):
        for old, new in (
            ("writer.pass == active && ", ""),
            ("sample.sampled != writer.output ||", ""),
            (" || writer.output.backing == depth.backing", ""),
            ("Aspect::depth, Operation::depth_geometry", "Aspect::depth, Operation::unknown"),
            ("copy.color_texture != active.request.color_texture || ", ""),
            (" || !depth_done || !color_done", ""),
            ("stage = Stage::taken;", "stage = Stage::copied;"),
            ("trace.depth = copy;", ""),
        ):
            with self.subTest(old=old):
                self.assertEqual(self.trace.count(old), 1)
                with self.assertRaises(AssertionError):
                    check_trace(self.trace.replace(old, new, 1))

    def test_source_checks_reject_omitted_fixture_calls(self):
        for old, new in (
            ("!record.depth_write(c.geometry)", "false /* !record.depth_write(c.geometry) */"),
            ("!record.complete_color(c.read_color, payload_size)", "false"),
            ("++later.viewport_pass;", ""),
            ('rejects_surface(&Surface::backing, "foreign backing")', "true"),
            ("unknown.operation = Operation::unknown;", "unknown.operation = Operation::depth_geometry;"),
            ("!record.take() && record.failed()", "true"),
        ):
            with self.subTest(old=old):
                self.assertEqual(self.cases.count(old), 1)
                with self.assertRaises(AssertionError):
                    check_cases(self.cases.replace(old, new, 1))


if __name__ == "__main__":
    unittest.main()
