# N2-scalar-suffixed-recovery-01

Independent, non-qualifying C++17 scalar model. This is additional source, not
LAB-05, a recovered original fixture, a Wasm guest, or an EGP worker/broker.
The original suffixed v2 reference and its missing-source gates remain open.

`scalar_oracle.h` supplies fixed 48-byte little-endian encoding, a pure request
preparation function and an exact-comparison acceptance/commit function.
The caller retains the original intent/request; guest replies cannot supply
new grants or authoritative state. Outcome enum names are local model labels,
not recovered ABI error codes. No exports are emitted or looked up.

`scalar_oracle_test.cpp` is an ordinary standalone test driver. It has literal
owner-7 golden bytes, denial/no mutation, retry/replay, current-grant and stale
checks, per-word corruption, overflow/bounds, zero rights and independent peer
progress. It is not wired into existing build or test manifests. Compile and
execution require a separately assigned native slot and frozen inputs; none
were performed while authoring this control.

Input sources: Plan/EGP-Technical-Specification.md section 2 and its owner-7
vector; the previously recovered original ABI/policy identities in the private
N2 recovery records. No lab source or binary was modified or reconstructed.
`begin_touch` is an already classified host event, not a raw contact state.
The model cannot establish contact-edge detection, scheduling, actor ownership
or process isolation; separate State objects only prove the modeled absence of
shared mutation when this driver is eventually run.

Not covered: actual guest memory/range checks, Wasm exports/traps, import
allowlists, GC, framework or payload validation, worker/IPC/cancellation,
authoring toolchains, cryptographic controls, filesystem/socket isolation,
platform parity, group/residency, costs or production conformance.
