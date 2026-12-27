"""Portable source controls for the in-memory resident cell move and its fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine/core/egp_world"
FIXTURES = ROOT / "egp-validation/tests/native_world"


class CellMoveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.move = compact((ENGINE / "cell_move.cpp").read_text(encoding="utf-8"))
        cls.fixture = compact((FIXTURES / "cell_move_cases.h").read_text(encoding="utf-8"))
        cls.observation = compact((FIXTURES / "cell_cases.h").read_text(encoding="utf-8"))
        cls.lifecycle = compact((ENGINE / "cell_lifecycle.cpp").read_text(encoding="utf-8"))

    def control(self, source, verify, *mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, compact(new))
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_retry_identity_is_exact_and_pending_candidate_stays_private(self):
        def verify(source):
            identity = body(source, "bool CellMoveRequest::operator==(")
            self.assertEqual(identity, compact(
                "return identity == other.identity && operation == other.operation && parent == other.parent && "
                "tail == other.tail && draft_revision == other.draft_revision && entry_revision == other.entry_revision && "
                "!(root < other.root) && !(other.root < root) && owner == other.owner && "
                "source == other.source && destination == other.destination;"))
            self.assertEqual(body(source, "CellMovePublication::prepare("), compact(
                "if (active->move) { return {}; } return stage(request, destination_ready);"))
            self.assertEqual(body(source, "CellMovePublication::prepare_successor("), compact(
                "if (!active->move || active->prior || request.operation == active->move->operation) { return {}; } "
                "return stage(request, destination_ready);"))
            require_order(body(source, "CellMovePublication::stage("),
                          "if (!destination_ready || request.identity != active->identity || !request.operation || "
                          "request.parent != active->number || request.tail != active->tail || "
                          "request.draft_revision != draft().revision() || request.entry_revision != draft().scene().entry.revision || "
                          "!request.owner || draft().id(request.root) != request.owner || !draft().member(request.owner) || "
                          "!cells().active(request.source) || !cells().active(request.destination) || !unchanged()) { return {}; }",
                          "if (pending) { if (pending->based_on(active) && pending->successor->move == request && "
                          "pending->event_count == world().events().size() && "
                          "pending->tag_revision == (tags() ? tags()->revision() : 0)) { return pending->ticket; } return {}; }",
                          "auto moved = draft();",
                          "const CellMoveTicket ticket{ world().epoch(), next };",
                          "pending = std::make_unique<Pending>(Pending{ ticket, active, std::move(successor), std::move(candidate), "
                          "world().events().size(), tags() ? tags()->revision() : 0 });",
                          "++next; return ticket;")
            self.assertNotIn("active.swap(", body(source, "CellMovePublication::stage("))

        self.control(self.move, verify, ("destination == other.destination", "true"),
                     ("identity == other.identity", "identity.save == other.identity.save"),
                     ("!(root < other.root) && !(other.root < root)", "!(root < other.root)"),
                     ("request.parent != active->number", "false"),
                     ("if (active->move) { return {}; }", "if (active->prior) { return {}; }"),
                     ("!active->move || active->prior ||", "!active->move ||"),
                     ("request.operation == active->move->operation", "false"),
                     ("if (pending->based_on(active) &&", "if ("),
                     ("Pending{ ticket, active,", "Pending{ ticket, active->original_pin,"),
                     ("pending->successor->move == request", "pending->successor->move.has_value()"),
                     ("pending->event_count == world().events().size()", "true"),
                     ("pending->tag_revision == (tags() ? tags()->revision() : 0)", "true"),
                     ("++next; return ticket;", "active.swap(pending->successor); ++next; return ticket;"))

    def test_two_exact_receipts_are_observations_only(self):
        def verify(source):
            self.assertEqual(body(source, "struct RetainedMove"), compact(
                "CellMoveRequest request; CellMoveReceipt receipt;"))
            self.assertEqual(body(source, "CellMoveReceipt outcome() const"), compact(
                "return { move->operation, number, tail, checkpoint->tick };"))
            self.assertEqual(body(source, "CellMovePublication::receipt("), compact(
                "if (active->move == request) { return active->outcome(); } "
                "if (active->prior && active->prior->request == request) { return active->prior->receipt; } return {};"))

        self.control(self.move, verify,
                     ("CellMoveRequest request; CellMoveReceipt receipt;", "Image parent; CellMoveReceipt receipt;"),
                     ("move->operation, number, tail,", "move->operation, number - 1, tail,"),
                     ("active->move == request", "active->move && active->move->operation == request.operation"),
                     ("active->prior->request == request", "active->prior->request.operation == request.operation"),
                     ("return active->prior->receipt;", "return active->outcome();"))

        def verify_slot(source):
            self.assertEqual(body(source, "bool current() const"), compact(
                "return live && same_image(selected, live->published());"))
            self.assertEqual(body(source, "receipt(const CellMoveRequest &request, const CellSaveIdentity &writer) const"),
                             compact("if (writer != scope || request.identity != scope || !current()) { return {}; } "
                                     "return live->receipt(request);"))
            self.assertEqual(body(source, "prepare_successor(const Image &expected_selected,"), compact(
                "if (next.identity != scope || !current() || !same_image(expected_selected, selected)) { return {}; } "
                "return live->prepare_successor(next, destination_ready);"))

        self.control(compact((ENGINE / "cell_move_owner.h").read_text(encoding="utf-8")), verify_slot,
                     ("writer != scope || request.identity != scope || !current()", "request.identity != scope || !current()"),
                     ("return live->receipt(request);", "live->prepare(request, true); return live->receipt(request);"),
                     ("same_image(selected, live->published())", "true"),
                     ("same_image(expected_selected, selected)", "expected_selected == selected"))

    def test_publish_requires_pending_ticket_and_exact_predecessor_then_adopts(self):
        def verify(source):
            require_order(body(source, "struct CellMovePublication::Pending"),
                          "Image parent;", "Image successor;")
            require_order(body(source, "struct CellMovePublication::Generation"),
                          "Image original_pin;", "std::optional<RetainedMove> prior;",
                          "std::uint64_t parent_attempt = 0;",
                          "std::uint64_t attempt = allocate_move_attempt();")
            self.assertEqual(body(source, "bool based_on(const Image &image) const noexcept"), compact(
                "return parent == image && !parent.owner_before(image) && !image.owner_before(parent);"))
            require_order(body(source, "CellMovePublication::stage("),
                          "auto moved = draft();",
                          "std::optional<Generation::RetainedMove> prior; if (active->move) { "
                          "prior.emplace(Generation::RetainedMove{ *active->move, active->outcome() }); }",
                          "auto successor = std::make_shared<const Generation>(Generation{ active->identity, active->number + 1, "
                          "active->tail + 1, std::move(moved), active->checkpoint, active->active_cells, active->types, "
                          "active->move ? active->original_pin : active, request, std::move(prior), active->attempt });",
                          "const CellMoveTicket ticket{ world().epoch(), next };",
                          "Pending{ ticket, active, std::move(successor), std::move(candidate),")
            self.assertEqual(body(source, "CellMovePublication::publish("), compact(
                "if (!pending || pending->ticket != ticket) { return {}; } auto staged = std::move(pending); "
                "if (!destination_ready || current_writer != active->identity || !staged->based_on(active) || "
                "ticket.epoch != world().epoch() || staged->event_count != world().events().size() || "
                "staged->tag_revision != (tags() ? tags()->revision() : 0) || !unchanged()) { return {}; } "
                "const auto &image = *staged->successor; const CellMoveReceipt result = image.outcome(); "
                "resident->adopt(*staged->cells); active.swap(staged->successor); return result;"))
            self.assertEqual(body(source, "CellLifecycle::adopt("), compact(
                "groups.swap(candidate.groups); membership.swap(candidate.membership); resume_origin = false;"))

        self.control(self.move + self.lifecycle, verify,
                     ("active->tail + 1, std::move(moved)", "active->tail, std::move(moved)"),
                     ("Image parent;", "const Image &parent;"),
                     ("Image original_pin;", "std::weak_ptr<const Generation> original_pin;"),
                     ("active->move ? active->original_pin : active", "active"),
                     ("std::move(prior), active->attempt", "std::move(prior)"),
                     ("std::move(prior), active->attempt", "std::move(prior), active->original_pin->attempt"),
                     ("std::move(prior), active->attempt", "std::move(prior), active->number"),
                     ("std::uint64_t attempt = allocate_move_attempt();", "std::uint64_t attempt = parent_attempt;"),
                     ("Pending{ ticket, active,", "Pending{ ticket, active->original_pin,"),
                     ("*active->move, active->outcome()", "request, active->outcome()"),
                     ("parent == image && !parent.owner_before(image) && !image.owner_before(parent)", "parent == image"),
                     ("if (!pending || pending->ticket != ticket) { return {}; }", "if (!pending) { return {}; }"),
                     ("current_writer != active->identity", "current_writer.save != active->identity.save"),
                     ("!staged->based_on(active)", "false"),
                     ("ticket.epoch != world().epoch()", "false"),
                     ("resident->adopt(*staged->cells);", "resident = std::move(staged->cells);"))

    def test_fixture_rejects_stale_or_changed_retry_without_accepting_null_preparation(self):
        def verify(source):
            exercise = body(source, "bool exercise()")
            require_order(exercise, "const CellMoveReceipt expected{ 80, 10, 24, 7 };",
                          "auto altered = move; altered.destination = east; auto stale = move; --stale.identity.term;",
                          "auto prior = owner->published(); const std::weak_ptr original_image{ prior }; "
                          "const Observation initial(owner->world());",
                          "const auto interrupted = owner->prepare(move, true);",
                          "if (!check(prior && interrupted && owner->prepare(move, true) == interrupted && "
                          "!owner->prepare(altered, true) && owner->published() == prior && !owner->receipt(move) && "
                          "initial.matches(owner->world()) && resident(*owner, saved, move, false),",
                          "const auto intact = [&] { return owner->published() == prior && !owner->receipt(move) && "
                          "live.matches(owner->world()) && resident(*owner, saved, move, false); };",
                          "!owner->prepare(stale, true) && !owner->prepare(foreign, true) && !owner->prepare(split, true) && "
                          "!owner->prepare(move, false) && intact(),",
                          "blocked && !owner->publish(*interrupted, scope, true) && owner->prepare(move, true) == blocked && "
                          "!owner->publish(*blocked, scope, false) && !owner->publish(*blocked, scope, true) && intact(),",
                          "fenced && !owner->publish(*fenced, stale.identity, true) && !owner->publish(*fenced, scope, true) && intact(),",
                          "ticket && owner->publish(*ticket, scope, true) == expected && live.matches(owner->world()) && "
                          "resident(*owner, saved, move, true),",
                          "auto successor = owner->published();",
                          "return owner->receipt(move) == expected && !owner->receipt(altered) && !owner->receipt(stale) && "
                          "!owner->prepare(move, true) && !owner->prepare(altered, true) && !owner->publish(*ticket, scope, true) && "
                          "owner->receipt(move) == expected && owner->published() == successor && resident(*owner, saved, move, true);",
                          "successor && successor != prior && retry() && live.matches(owner->world())")

        self.control(self.fixture, verify,
                     ("prior && interrupted &&", "prior &&"),
                     ("!owner->prepare(altered, true) &&\n\t\t\t\t\t\towner->published() == prior",
                      "owner->published() == prior"),
                     ("--stale.identity.term;", "--stale.tail;"),
                     ("owner->prepare(move, true) == blocked", "owner->prepare(move, true).has_value()"),
                     ("!owner->publish(*fenced, stale.identity, true)", "!owner->publish(*fenced, scope, false)"),
                     ("!owner->receipt(altered)", "true"),
                     ("successor && successor != prior", "successor"))

    def test_independent_recovery_and_live_handle_checks(self):
        def verify(source):
            require_order(body(source, "bool exercise()"),
                          "owner.reset();", "owner = Publication::recover(registry, *clock, scope, prior, policy);",
                          "owner && owner->published() == prior && owner->world().epoch() != initial.epoch && "
                          "!owner->receipt(move) && resident(*owner, saved, move, false),",
                          "const Observation live(owner->world());",
                          "owner->publish(*ticket, scope, true) == expected && live.matches(owner->world())",
                          "prior.reset(); for (int cut = 0; cut < 2; ++cut) { "
                          "const Observation previous(owner->world()); owner.reset();",
                          "!Publication::recover(registry, *clock, scope, {}, policy) && "
                          "!Publication::recover(registry, *clock, stale.identity, successor, policy),",
                          "owner = Publication::recover(registry, *clock, scope, successor, policy);",
                          "owner && owner->world().epoch() != previous.epoch,",
                          "for (const auto handle : previous.handles) { if (!check(!owner->world().alive(handle),",
                          "const Observation restored(owner->world()); if (!check(retry() && restored.matches(owner->world()),")
            observation = body(source, "struct Observation")
            require_order(observation, "handles.push_back(world.find(record.id));")
            require_order(body(observation, "bool matches("),
                          "epoch != world.epoch()", "world.find(records[index].id) != handles[index] || !world.alive(handles[index])",
                          "return false;", "return true;")
            require_order(body(source, "CellMovePublication::recover("),
                          "if (!image || image->identity != identity || !image->checkpoint || !registry.frozen() ||",
                          "new CellMovePublication(registry, clock, image)",
                          "!result->scene.restore(*image->checkpoint, clock.completed())",
                          "image->draft, image->checkpoint->records, image->active_cells",
                          "if (!result->unchanged()) { return nullptr; } return result;")

        self.control(self.fixture + self.observation + self.move, verify,
                     ("owner->world().epoch() != initial.epoch", "true"),
                     ("owner->publish(*ticket, scope, true) == expected && live.matches(owner->world())",
                      "owner->publish(*ticket, scope, true) == expected"),
                     ("cut < 2", "cut < 1"),
                     ("owner = Publication::recover(registry, *clock, scope, successor, policy);",
                      "owner = Publication::recover(registry, *clock, scope, prior, policy);"),
                     ("!owner->world().alive(handle)", "true"),
                     ("world.find(records[index].id) != handles[index]", "false"),
                     ("!image || image->identity != identity", "!image"),
                     ("retry() && restored.matches(owner->world())", "restored.matches(owner->world())"))


    def test_successor_alone_retains_prior_through_historical_recovery(self):
        def verify(source):
            require_order(source,
                          "auto prior = owner->published(); const std::weak_ptr original_image{ prior };",
                          "auto successor = owner->published(); const std::weak_ptr committed_image{ successor };",
                          "successor && successor != prior && retry() && live.matches(owner->world())")
            require_order(source,
                          "prior.reset(); for (int cut = 0; cut < 2; ++cut) { "
                          "const Observation previous(owner->world()); owner.reset(); if (cut == 0) { "
                          "const auto parent = original_image.lock();",
                          'if (!check(parent && parent != successor, "successor retains the original predecessor")) '
                          "{ return false; }",
                          "const auto historical = Publication::recover(registry, *clock, scope, parent, policy);",
                          "if (!check(historical && historical->published() == parent && !historical->receipt(move) && "
                          'resident(*historical, saved, move, false), "retained parent still owns east without a move receipt")) '
                          "{ return false; } }",
                          "!Publication::recover(registry, *clock, scope, {}, policy)",
                          "owner = Publication::recover(registry, *clock, scope, successor, policy);",
                          "owner && owner->world().epoch() != previous.epoch",
                          "retry() && restored.matches(owner->world())",
                          'owner.reset(); if (!check(!original_image.expired(), '
                          '"the retained successor still owns its parent after reconstruction")) { return false; } '
                          'successor.reset(); return check(committed_image.expired() && original_image.expired(), '
                          '"releasing the final successor releases both generations");')

        self.control(body(self.fixture, "bool exercise()"), verify,
                     ("const std::weak_ptr original_image{ prior };", "const auto original_image = prior;"),
                     ("const std::weak_ptr committed_image{ successor };", "const auto committed_image = successor;"),
                     ("prior.reset();", ""),
                     ("owner.reset(); if (cut == 0)", "if (cut == 0)"),
                     ("const auto parent = original_image.lock();", "const auto parent = successor;"),
                     ("parent && parent != successor", "parent != nullptr"),
                     ("Publication::recover(registry, *clock, scope, parent, policy)",
                      "Publication::recover(registry, *clock, scope, successor, policy)"),
                     ("!historical->receipt(move)", "historical->receipt(move).has_value()"),
                     ("resident(*historical, saved, move, false)", "resident(*historical, saved, move, true)"),
                     ("!original_image.expired()", "original_image.expired()"),
                     ("successor.reset();", ""),
                     ("committed_image.expired() && original_image.expired()", "committed_image.expired()"))


    def test_competing_requests_preserve_the_reload_and_original_move_tickets(self):
        def verify(source):
            require_order(source,
                          "owner.reset(); { const auto crossing = Publication::recover(registry, *clock, scope, prior, policy);",
                          'if (!check(crossing && resident(*crossing, saved, move, false), "recover resident cells for the crossing")) '
                          "{ return false; }",
                          "const auto pending = crossing->prepare(move, true); auto &cells = crossing->cells();",
                          'if (!check(pending && cells.deactivate(west), "destination unloads after move preparation")) '
                          "{ return false; }",
                          "const auto reload = cells.prepare(west); const Observation unloaded(crossing->world());",
                          "if (!check(reload && !crossing->publish(*pending, scope, true) && !crossing->cancel(*pending) && "
                          "crossing->published() == prior && !crossing->receipt(move) && "
                          "!cells.active(west) && owns(cells, east_root, east_root, east) && owns(cells, east_child, east_root, east) && "
                          "cells.cancel(reload) && !cells.cancel(reload) && unloaded.matches(crossing->world()) && "
                          "crossing->world().retired_ids() == std::vector<StableId>{ west_root, west_child }, "
                          '"move refusal preserves the independent reload ticket, surviving owners and destination reservations")) '
                          "{ return false; } }",
                          "owner = Publication::recover(registry, *clock, scope, prior, policy);",
                          "const auto ticket = owner->prepare(move, true);",
                          "if (!check(ticket && !owner->prepare(stale, true) && !owner->prepare(altered, true) && "
                          "!owner->prepare(move, false) && owner->prepare(move, true) == ticket && intact(), "
                          '"rejected competing prepares preserve the original pending ticket through publication")) { return false; }',
                          "if (!check(ticket && owner->publish(*ticket, scope, true) == expected && live.matches(owner->world()) && "
                          "resident(*owner, saved, move, true),")

        self.control(body(self.fixture, "bool exercise()"), verify,
                     ("ticket && !owner->prepare(stale, true) && !owner->prepare(altered, true) && "
                      "!owner->prepare(move, false) &&", "ticket &&"),
                     ("owner->prepare(move, true) == ticket", "owner->prepare(move, true).has_value()"),
                     ("owner->prepare(move, true) == ticket && intact()", "owner->prepare(move, true) == ticket"),
                     ("pending && cells.deactivate(west)", "pending.has_value()"),
                     ("const auto reload = cells.prepare(west);", "const auto reload = cells.prepare(east);"),
                     ("!crossing->publish(*pending, scope, true)", "!crossing->publish(*pending, scope, false)"),
                     ("!crossing->cancel(*pending) &&", ""),
                     ("crossing->published() == prior && !crossing->receipt(move)", "!crossing->receipt(move)"),
                     ("cells.cancel(reload) && !cells.cancel(reload) &&", "cells.cancel(reload) &&"),
                     ("unloaded.matches(crossing->world()) &&", ""),
                     ("crossing->world().retired_ids() == std::vector<StableId>{ west_root, west_child }", "true"))


if __name__ == "__main__":
    unittest.main()
