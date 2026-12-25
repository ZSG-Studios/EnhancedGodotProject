# Glaze coverage at the EGP pin

The EGP checkout pins Glaze at `ee58258b2dc940ee073d4661b0991181d6340589`.
The [official manual](https://stephenberry.github.io/glaze/) documents the
upstream API. The pinned headers and CTest results determine EGP availability.

| Family | Pinned source | EGP boundary and verification |
| --- | --- | --- |
| JSON text and generic values | `json.hpp`, `json/generic_fwd.hpp` | `GlazeJSON` wraps Variant, Array and Dictionary. `parse_utf8` provides a length-aware input for files and streams. The codec scene exercises signed limits, UTF-8, nulls, malformed inputs, and formatting. |
| Binary BEVE | `beve.hpp`, `beve/header.hpp` | `GlazeBEVE` reads and writes string-key objects, generic arrays, null, bool, UTF-8 strings, integers through 64 bits, and 32- or 64-bit floats. The separate packed API supports five numeric Godot packed array types. Native CTest migrates fixed v1 scalar and structured variants to v2. The structured fixture covers a full-width unsigned integer, UTF-8, packed integers, and truncated prefixes. Native v1 positional tags require the original C++ alternative order. Tagged v1 variants have no Godot or C# decoder. |
| Files, streams, directory I/O and logging | `file/`, `core/read.hpp`, `core/write.hpp`, `record/`, `trace/` | The runtime scene exercises bounded BEVE buffers through Godot `FileAccess`. CTest covers a native delimited BEVE stream. Filesystem traversal, watchers, trace and recorders remain available to native consumers and lack EGP runtime wrappers. |
| Reflection, enum and schema metadata, wrappers | `reflection/`, `json/schema.hpp`, `core/`, `ext/` | C++ types and metadata instantiate at compile time through `gde::glaze`. CTest exercises struct reflection and schema generation. C# runtime Variants have no C++ reflection descriptors. C++26 reflection needs a compiler supporting P2996. |
| JSON Pointer, Patch, Merge Patch and JMESPath | `json/json_ptr.hpp`, `json/patch.hpp`, `json/jmespath.hpp` | CTest covers all four operations. Godot and C# adapters take JSON text and return Variants. JMESPath follows the pinned Glaze reader's supported expressions. |
| Partial and lazy reads and field validation | `json/lazy.hpp`, `beve/lazy.hpp`, `json/read.hpp` | CTest exercises lazy JSON array and object traversal and lazy BEVE field selection. Typed partial writes, native field validation coverage and managed lazy handles remain pending. |
| SQLite JSONB | `jsonb/` | `GlazeJSON` encodes and decodes Variants in the [SQLite JSONB format](https://sqlite.org/jsonb.html). The Godot query scene reads a payload produced by SQLite 3.49.1 and round-trips a separate payload through Glaze. |
| BSON, CBOR, CSV, MessagePack, TOML, YAML and Stencil | `bson/`, `cbor/`, `csv/`, `msgpack/`, `toml/`, `yaml/`, `stencil/` | CTest exercises native format round trips and template rendering. Format-specific Godot and C# wrappers remain pending. |
| Erlang External Term Format | `eetf/`, `eetf.hpp` | Upstream opts in through `glaze_EETF_FORMAT` and requires Erlang headers and libraries. EGP has no Erlang dependency. |
| HTTP, routing, REST registry, WebSocket, TLS | `net/`, `ext/glaze_asio.hpp` | The EGP build configures no Asio backend and exposes no Godot or C# transport APIs. Native testing requires standalone Asio or Boost.Asio. TLS also requires OpenSSL and `GLZ_ENABLE_SSL`. |
| JSON-RPC, REPE, registries and shared-library interfaces | `ext/jsonrpc.hpp`, `rpc/`, `api/` | CTest exercises in-process JSON-RPC dispatch and notification semantics without transport dependencies. REPE and native registry/shared-library suites remain pending. Transport tests require a loopback adapter and available dependencies. |
| Thread pools, concurrent containers, SIMD and internals | `thread/`, `containers/`, `simd/`, `hardware/`, `hash/`, `util/` | Native implementation or authoring-side utilities. Managed bindings expose operation-level behavior rather than internal memory and threading types. |

A Godot Variant integer is signed 64-bit. An exact unsigned value decoded by
Glaze above `long.MaxValue` produces a Variant range error. Glaze's generic
number readers may use a floating-point fallback for literals beyond the
native integer representations. Exact values in that domain need an
application-level string representation. Native typed C++ APIs can represent
the full `uint64_t` range.

JSON, JSONB, and generic BEVE represent Godot Vector2, Vector3, and Vector4
values as component arrays. Their integer variants retain integer components.
Rect2 and Rect2i store position x and y followed by width and height. Packed
vector arrays store one component array per vector. Color retains its text
representation. These encodings decode to ordinary Godot arrays or strings.
Unsupported Variant types, such as Object and Quaternion, produce a codec
error. The handwritten C# serializers surface that error as a FormatException.
