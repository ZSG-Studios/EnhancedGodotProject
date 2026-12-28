#include "scalar_binding.h"
#include <limits>

namespace egp::guest::binding {
Operation Ids::operation() noexcept {
    if (operation_ == std::numeric_limits<std::uint64_t>::max()) return {};
    return {++operation_};
}
Generation Ids::generation() noexcept {
    if (generation_ == std::numeric_limits<std::uint32_t>::max()) return {};
    return {++generation_};
}
namespace {
bool same(const scalar::Snapshot &a, const scalar::Snapshot &b) noexcept {
    return a.owner == b.owner && a.generation == b.generation &&
        a.sequence == b.sequence && a.grants == b.grants && a.steps == b.steps &&
        a.hits == b.hits && a.committed_movement == b.committed_movement;
}
bool same(const scalar::Intent &a, const scalar::Intent &b) noexcept {
    return a.requested == b.requested && a.x_mm == b.x_mm && a.dx == b.dx &&
        a.touch_begin == b.touch_begin;
}
}
Book::Book(const Identity &i) noexcept : identity_(i) {
    if (i.key.domain.value && i.key.owner && i.key.worker.value &&
        i.target.world_lifetime && i.target.stable && i.target.handle.epoch &&
        i.target.handle.generation) life_ = Life::live;
}
const Book::Entry *Book::find(Operation id) const noexcept {
    if (!id.value) return nullptr;
    for (std::size_t n = 0; n < used_; ++n)
        if (entries_[n].id == id) return &entries_[n];
    return nullptr;
}
bool Book::pending() const noexcept {
    for (std::size_t n = 0; n < used_; ++n)
        if (entries_[n].outcome == Outcome::pending) return true;
    return false;
}
Admission Book::admit(Operation id, const Context &ctx,
        const scalar::Snapshot &s, const scalar::Intent &intent, std::uint64_t now) noexcept {
    if (life_ != Life::live || cancelled_) return {Code::retiring, id};
    if (!(ctx.identity == identity_) || !ctx.authority || !ctx.tick ||
        s.owner != identity_.key.owner || s.generation != identity_.key.worker.value)
        return {Code::invalid, id};
    if (now >= ctx.deadline) return {Code::expired, id};
    if (id.value) {
        const auto *e = find(id);
        if (!e) return {Code::unknown, id};
        if (!(e->context == ctx) || !same(e->snapshot, s) || !same(e->intent, intent))
            return {Code::stale, id};
        return {e->outcome == Outcome::pending ? Code::pending_duplicate :
            Code::terminal_duplicate, id};
    }
    // No ledger publication exists here. A retained candidate seals this book
    // against new work; continuing from an uncommitted candidate is forbidden.
    for (std::size_t n = 0; n < used_; ++n)
        if (entries_[n].outcome == Outcome::candidate) return {Code::terminal, {}};
    if (pending()) return {Code::busy, {}};
    if (used_ == capacity) return {Code::capacity, {}};
    const auto p = scalar::prepare(s, intent);
    if (p.status != scalar::Status::prepared) return {Code::invalid, {}};
    id = ids_.operation();
    if (!id.value) return {Code::exhausted, {}};
    entries_[used_++] = {id, ctx, s, intent, p.transaction, Outcome::pending, {}};
    return {Code::admitted, id};
}
Evaluation Book::evaluate(Operation id, const Context &ctx,
        const scalar::Snapshot &s, const scalar::Record &reply, std::uint64_t now) const noexcept {
    const auto *e = find(id);
    if (!e) return {Code::unknown, {}};
    if (e->outcome != Outcome::pending) return {Code::terminal, {}};
    if (life_ != Life::live || cancelled_) return {Code::retiring, {}};
    if (now >= e->context.deadline) return {Code::expired, {}};
    if (!(e->context == ctx) || !same(e->snapshot, s)) return {Code::stale, {}};
    auto value = scalar::stage(s, e->prepared, reply);
    if (value.status != scalar::Status::staged) return {Code::invalid, {}};
    return {Code::admitted, value};
}
Code Book::finish(Operation id, Outcome outcome) noexcept {
    if (outcome != Outcome::rejected && outcome != Outcome::stale &&
        outcome != Outcome::cancelled && outcome != Outcome::unavailable) return Code::invalid;
    for (std::size_t n = 0; n < used_; ++n) {
        auto &e = entries_[n];
        if (!(e.id == id)) continue;
        if (e.outcome != Outcome::pending) return Code::terminal;
        e.outcome = outcome;
        if (life_ == Life::retiring && !pending()) life_ = Life::retired;
        return Code::admitted;
    }
    return Code::unknown;
}
Code Book::expire(Operation id, std::uint64_t now) noexcept {
    for (std::size_t n = 0; n < used_; ++n) {
        auto &e = entries_[n];
        if (!(e.id == id)) continue;
        if (e.outcome != Outcome::pending) return Code::terminal;
        if (life_ != Life::live || cancelled_) return Code::retiring;
        if (now < e.context.deadline) return Code::invalid;
        e.outcome = Outcome::expired;
        return Code::expired;
    }
    return Code::unknown;
}
Code Book::retain_candidate(Operation id, const Context &ctx,
        const scalar::Snapshot &s, const scalar::Record &reply, std::uint64_t now) noexcept {
    const auto result = evaluate(id, ctx, s, reply, now);
    if (result.code != Code::admitted) return result.code;
    for (std::size_t n = 0; n < used_; ++n) {
        if (!(entries_[n].id == id)) continue;
        entries_[n].candidate = result.candidate;
        entries_[n].outcome = Outcome::candidate;
        return Code::admitted;
    }
    return Code::unknown;
}
void Book::cancel() noexcept {
    cancelled_ = true;
    retire();
    for (std::size_t n = 0; n < used_; ++n)
        if (entries_[n].outcome == Outcome::pending) entries_[n].outcome = Outcome::cancelled;
    if (life_ == Life::retiring) life_ = Life::retired;
}
void Book::retire() noexcept {
    if (life_ == Life::live) life_ = pending() ? Life::retiring : Life::retired;
}
} // namespace egp::guest::binding
