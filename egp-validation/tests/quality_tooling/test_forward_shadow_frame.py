"""Source and mutation checks for the CPU-only shadow frame join. No frame data."""

import unittest

from test_forward_shadow_writes import RENDERING, body, compact, require_order


def header(name):
    return compact((RENDERING / f"forward_shadow_{name}.h").read_text(encoding="utf-8-sig"))


def check_writes(source):
    require_order(body(source, "bool writer_matches("), "writer.pass == active", "writer.operation == operation",
                  "out.aspect == aspect")
    require_order(body(source, "bool depth_write("), "writer_matches(writer, Aspect::depth, Operation::depth_geometry)")
    require_order(body(source, "bool color_write("), "writer_matches(writer, Aspect::color, Operation::final_tonemap)")
    for role in ("depth", "color"):
        require_order(body(source, f"bool complete_{role}("), f"{role}_done || copy != trace.{role} || size != bytes",
                      "return reject();", f"{role}_done = true;")
    require_order(body(source, "std::optional<Lineage> take()"), "stage != Stage::copied || !depth_done || !color_done",
                  "invalidate();", "return std::nullopt;", "stage = Stage::taken;", "return trace;")


def check_transfer(source):
    require_order(body(source, "bool region("), "stage != Stage::recording || key != receipt.key",
                  "part.source_offset != covered || part.payload_offset != covered",
                  "!part.size || part.size % 4 || part.size > payload_bytes - covered",
                  "return reject();", "covered += part.size;")
    require_order(body(source, "bool finalize("), "key != receipt.key || !success || covered != payload_bytes",
                  "return reject();", "stage = Stage::finalized;")
    require_order(body(source, "bool complete("), "stage != Stage::finalized || key != receipt.key",
                  "!success || size != payload_bytes", "return reject();", "stage = Stage::completed;")
    require_order(body(source, "std::optional<TransferReceipt> take()"),
                  "if (stage != Stage::completed) { cancel(); return std::nullopt; }",
                  "stage = Stage::taken;", "return receipt;")
    require_order(body(source, "void cancel()"), "stage = Stage::rejected;")


def check_labels(source):
    require_order(body(source, "bool valid("), "writer.operation == Operation::depth_geometry",
                  "depth.aspect == Aspect::depth", "label.aspect == Aspect::color",
                  "label.attachment != depth.attachment && label.backing != depth.backing")
    require_order(body(source, "bool probe("), "samples.size() != width * height", "return false;",
                  "sample.token != receiver_token", "return false;")
    require_order(body(source, "bool accept("), "readback.scope != active || !readback.download || !readback.complete",
                  "return false;", "control.token != caster_token", "return false;",
                  "return probe(readback.shadow, shadow_top) && probe(readback.lit, lit_top);")


def check_frame(source):
    require_order(body(source, "void cancel()"), "if (!taken && error == FrameFailure::none)",
                  "error = FrameFailure::cancelled;")
    require_order(body(source, "std::optional<FrameBacking> reject("), "error = reason;", "return std::nullopt;")
    require_order(body(source, "bool distinct("), "return a.attachment != b.attachment && a.backing != b.backing;")
    require_order(body(source, "bool before("), "return a.epoch < b.epoch || (a.epoch == b.epoch && a.index < b.index);")
    require_order(body(source, "bool same_command("), "return a.epoch == b.epoch && a.index == b.index;")
    require_order(body(source, "bool uses_command("), "i < receipt.count", "receipt.regions[i].command",
                  "same_command(part, command)", "return true;", "return false;")

    take = body(source, "std::optional<FrameBacking> take(")
    require_order(take,
                  "if (error != FrameFailure::none) { return std::nullopt; }",
                  "if (taken) { return reject(FrameFailure::consumed); }",
                  "const auto writes = record.take();", "const auto d = depth.take();", "const auto c = color.take();",
                  "if (!writes) { return reject(FrameFailure::writes); }",
                  "const Dispatch &sample = writes->depth.dispatch;", "const Writer &opaque = sample.writer;",
                  "const Writer &final = writes->color.writer;")
    # Check complete rejecting conditions, including the operators joining the roles.
    guards = (
        ("transfer", """!d || !c || d->key != TransferKey{writes->depth} || c->key != TransferKey{writes->color} ||
                     !d->count || !c->count || !before(d->regions[d->count - 1].command, final.command)"""),
        ("pass", """frame.pass != opaque.pass || frame.pass != final.pass || frame.labels.depth != opaque ||
                 !frame.draw_token || frame.draw_token != frame.labels.draw_token"""),
        ("draws", "frame.draw_count != 1 || frame.instance_count != 2 || frame.rows.size() != 2"),
        ("draws", """row.instance_index < frame.first_instance ||
                  row.instance_index - frame.first_instance >= frame.instance_count"""),
        ("alias", """!distinct(label, opaque.output) || !distinct(label, final.output) ||
                  !distinct(opaque.output, final.output) || !distinct(scene, label) ||
                  !distinct(scene, opaque.output) || !distinct(scene, final.output)"""),
        ("tonemap", """!scene.attachment || !scene.backing || scene.aspect != Aspect::color ||
                    scene.mip != 0 || scene.layer != 0 || frame.tonemap_input != scene ||
                    frame.tonemap_command != final.command"""),
        ("coverage", "!frame.stored || !frame.uninterrupted"),
        ("labels", "!table"),
        ("copy", """copy.scope != frame.labels || copy.source != label || copy.regions != 1 ||
                 copy.bytes != TransferTracker::payload_bytes || !copy.download ||
                 copy.download == writes->depth.download || copy.download == writes->color.download ||
                 !cmd.epoch || cmd.index < 0 || cmd.ordinal < 0 || !before(opaque.command, cmd) ||
                 same_command(cmd, sample.command) ||
                 same_command(cmd, final.command) ||
                 uses_command(*d, cmd) || uses_command(*c, cmd)"""),
        ("readback", "frame.readback.download != copy.download || !table->accept(frame.readback)"),
    )
    require_order(take, "const Writer &final = writes->color.writer;",
                  *(f"if ({condition}) {{ return reject(FrameFailure::{name}); }}" for name, condition in guards),
                  "taken = true; return FrameBacking{*writes, frame.labels};")
    require_order(take, "for (const LabelRow &row : frame.rows)", "row.instance_index < frame.first_instance",
                  "const Surface &label = frame.labels.attachment;", "const Surface &scene = frame.scene_color;",
                  "return reject(FrameFailure::coverage);",
                  "const auto table = LabelTable::create(frame.labels, frame.receiver, frame.caster, frame.rows);",
                  "const LabelCopy &copy = frame.copy;", "const Command &cmd = copy.command;", "copy.scope != frame.labels")
    if take.count("return") != len(guards) + 4:
        raise AssertionError("unexpected early result in FrameRecord::take")


def check_transfer_refusal_cases(source):
    require_order(body(source, "bool complete_transfer("),
                  "return tracker.begin(key) && tracker.region(key, {command, 0, 0, payload_bytes}) && "
                  "tracker.finalize(key, true) && tracker.complete(key, payload_bytes, true);")

    rejects = body(source, "bool rejects(")
    require_order(rejects,
                  "WriteRecord writes; TransferTracker depth; TransferTracker color; FrameRecord frame;",
                  "auto depth_key = in.depth_copy;",
                  "if (producer == Producer::foreign_depth) { depth_key.download = in.label_copy.download + 1; }",
                  "if (!check((producer == Producer::no_writes || record_writes(writes, in)) && "
                  "(producer == Producer::no_depth || complete_transfer(depth, depth_key, depth_key.command)) && "
                  "(producer == Producer::no_color || complete_transfer(color, color_key, color_key.command)),",
                  "return false;",
                  "if (producer == Producer::cancelled_depth) { depth.cancel(); if (!check(depth.failed(),",
                  "return false;",
                  "return check(!frame.take(observation, writes, depth, color) && frame.failure() == expected && "
                  "!frame.take(in.observation(), writes, depth, color) && frame.failure() == expected, description);")

    require_order(body(source, "bool role_and_completion_refusals("),
                  'rejects(in, observation, FrameFailure::transfer, "reject a foreign finalized color transfer", '
                  'Producer::foreign_color) &&',
                  'rejects(in, observation, FrameFailure::transfer, "reject a foreign finalized depth transfer", '
                  'Producer::foreign_depth) &&',
                  'rejects(in, observation, FrameFailure::transfer, "reject a pre-cancelled completed depth transfer", '
                  'Producer::cancelled_depth) &&',
                  'rejects(in, observation, FrameFailure::readback, '
                  '"coherent identity metadata cannot replace label readback");')
    require_order(body(source, "bool run_forward_shadow_frame_cases()"),
                  "const Inputs input; const bool identity = identity_refusals(input);",
                  "const bool roles = role_and_completion_refusals(input); return identity && roles;")


def reject_mutations(check, source, changes):
    check(source)
    for old, new in changes:
        needle = compact(old)
        if source.count(needle) != 1:
            raise AssertionError(f"expected one mutation site for {old}")
        try:
            check(source.replace(needle, compact(new)))
        except AssertionError:
            continue
        raise AssertionError(f"accepted mutation of {old}")


class ForwardShadowFrameTests(unittest.TestCase):
    def test_writes_require_both_completed_roles(self):
        reject_mutations(check_writes, header("writes"), (
            ("Aspect::depth, Operation::depth_geometry", "Aspect::color, Operation::depth_geometry"),
            ("Aspect::color, Operation::final_tonemap", "Aspect::depth, Operation::final_tonemap"),
            ("copy != trace.depth", "false"),
            ("copy != trace.color", "false"),
            ("|| !depth_done", ""),
            ("|| !color_done", ""),
        ))

    def test_transfers_require_contiguous_finalized_delivery(self):
        reject_mutations(check_transfer, header("transfer"), (
            ("part.payload_offset != covered", "false"),
            ("covered != payload_bytes", "covered > payload_bytes"),
            ("!success || size != payload_bytes", "false"),
            ("stage != Stage::completed", "stage != Stage::finalized"),
            ("if (stage != Stage::completed) {",
             "if (stage != Stage::completed && stage != Stage::rejected) {"),
            ("void cancel() { stage = Stage::rejected; }", "void cancel() { stage = Stage::completed; }"),
        ))

    def test_labels_require_both_full_probes_and_completed_read(self):
        reject_mutations(check_labels, header("labels"), (
            ("label.aspect == Aspect::color", "label.aspect == Aspect::depth"),
            ("samples.size() != width * height", "samples.size() > width * height"),
            ("!readback.complete", "false"),
            ("control.token != caster_token", "false"),
            ("&& probe(readback.lit, lit_top)", ""),
        ))

    def test_join_requires_all_producers_and_terminal_cancellation(self):
        reject_mutations(check_frame, header("frame"), (
            ("error = FrameFailure::cancelled;", "error = FrameFailure::none;"),
            ("if (error != FrameFailure::none)", "if (false)"),
            ("return reject(FrameFailure::consumed);", "return std::nullopt;"),
            ("taken = true;", "taken = false;"),
            ("const auto writes = record.take();", ""),
            ("if (!writes)", "if (false)"),
            ("const auto d = depth.take();", "const auto d = color.take();"),
            ("const auto c = color.take();", ""),
            ("!d || !c", "!d && !c"),
            ("d->key != TransferKey{writes->depth}", "d->key != TransferKey{writes->color}"),
            ("c->key != TransferKey{writes->color}", "false"),
            ("d->regions[d->count - 1]", "d->regions[0]"),
        ))

    def test_frame_cases_exercise_foreign_and_cancelled_depth_transfers(self):
        reject_mutations(check_transfer_refusal_cases, header("frame_cases"), (
            ("depth_key.download = in.label_copy.download + 1;", "depth_key.download = in.depth_copy.download;"),
            ("complete_transfer(depth, depth_key, depth_key.command)",
             "complete_transfer(depth, in.depth_copy, in.depth_copy.command)"),
            ("tracker.finalize(key, true) && tracker.complete(key, payload_bytes, true)",
             "tracker.finalize(key, true)"),
            ("if (producer == Producer::cancelled_depth) {", "if (producer == Producer::no_depth) {"),
            ("depth.cancel();", ""),
            ("!check(depth.failed(),", "!check(true,"),
            ('FrameFailure::transfer, "reject a foreign finalized depth transfer"',
             'FrameFailure::readback, "reject a foreign finalized depth transfer"'),
            ("Producer::cancelled_depth) &&", "Producer::no_depth) &&"),
            ("!frame.take(in.observation(), writes, depth, color) && frame.failure() == expected,", "true,"),
            ("return identity && roles;", "return identity;"),
        ))

    def test_roles_and_pass_cannot_be_substituted(self):
        reject_mutations(check_frame, header("frame"), (
            ("frame.pass != opaque.pass", "false"),
            ("frame.pass != final.pass", "false"),
            ("frame.labels.depth != opaque", "frame.labels.depth.pass != opaque.pass"),
            ("frame.draw_token != frame.labels.draw_token", "false"),
            ("a.attachment != b.attachment && a.backing != b.backing", "a.attachment != b.attachment"),
            ("!distinct(label, final.output)", "false"),
            ("!distinct(label, opaque.output)", "false"),
            ("frame.tonemap_input != scene", "frame.tonemap_input != final.output"),
            ("frame.tonemap_command != final.command", "false"),
            ("copy.source != label", "copy.source != opaque.output"),
            ("copy.download == writes->color.download", "false"),
            ("same_command(cmd, final.command)", "false"),
            ("uses_command(*d, cmd) || uses_command(*c, cmd)", "false"),
        ))

    def test_partial_or_unproven_coverage_cannot_publish(self):
        reject_mutations(check_frame, header("frame"), (
            ("frame.draw_count != 1", "frame.draw_count < 1"),
            ("frame.rows.size() != 2", "false"),
            ("frame.instance_count != 2", "false"),
            ("row.instance_index - frame.first_instance >= frame.instance_count", "false"),
            ("!frame.stored || !frame.uninterrupted", "!frame.stored && !frame.uninterrupted"),
            ("return reject(FrameFailure::coverage);", "return FrameBacking{*writes, frame.labels};"),
            ("copy.regions != 1", "false"),
            ("copy.bytes != TransferTracker::payload_bytes", "false"),
            ("frame.readback.download != copy.download", "false"),
            ("!table->accept(frame.readback)", "false"),
        ))


if __name__ == "__main__":
    unittest.main()
