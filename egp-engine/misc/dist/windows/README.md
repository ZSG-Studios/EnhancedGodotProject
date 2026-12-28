# Windows distribution artifacts

EGP supports Windows x64 Mono with Vulkan and Forward+. This .NET 11-only
successor qualifies SDK 11.0.101 and runtime 11.0.1 with net11.0 managed products;
production admission is stable major 11 at those minimums, with SDK latestPatch
and runtime LatestPatch policy;
there is no .NET 10 fallback. Consume the matching receipt-bound editor bundle,
API/SDK, export templates and exported-project ZIP. Retain the recorded file
layout, dependencies, console artwork, licenses and notices.

The retained `godot.iss`/`modpath.pas` manual installer is historical and still
contains obsolete D3D12 payload requirements. It is not a qualified distribution
route for this successor. No Setup or PATH-registration feature is claimed.
