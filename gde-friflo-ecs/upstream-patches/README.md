# Patches to the pinned Friflo.Engine.ECS copy

The build exports `Friflo.Engine.ECS` at the pinned commit
`3929d8ea29c1f80baa48fc21866969a198f321c9` and then applies each `*.patch`
here, in name order, to the exported copy. The submodule checkout itself stays
pristine. Apply from the export root with line-ending conversion off, because
upstream mixes CRLF and LF files and the patch keeps each file's own endings:

```sh
git -c core.autocrlf=false apply --whitespace=nowarn <patch>
```

## 0001-net11-trimming-and-sourcelink.patch

Clears the warnings the .NET 11 build of the upstream project reported.

- **NU1510** (`Friflo.Engine.ECS.csproj`): the
  `System.Runtime.CompilerServices.Unsafe` package is referenced only for
  `netstandard2.1` (Unity); .NET 5 and later include it.
- **SourceLink** (new `src/Directory.Build.targets`): the exported copy has no
  `.git` folder, so the build is given the real identity instead of querying
  Git: `RepositoryUrl` https://github.com/friflo/Friflo.Engine.ECS, the pinned
  commit as `SourceRevisionId` / `RepositoryCommit`, and one `SourceRoot` at the
  export root with that commit. The PDB's source link then maps `/_/*` to
  `raw.githubusercontent.com/friflo/Friflo.Engine.ECS/<commit>/*`. The revision
  in that file must equal the pin in `egp-tools/xmake/managed/metadata.py`
  (`FRIFLO_REV`).
- **IL3050** (`ComponentEnum.cs`, `TagEnum.cs`): `Enum.GetValues(typeof(TEnum))`
  becomes `Enum.GetValues<TEnum>()` on .NET 5 and later.
- **IL2090** (same files): the enum member is read with `GetField`, and `TEnum`
  is annotated `PublicFields` on the two helper classes and on the public
  `ComponentType.AsEnum<TEnum>()` and `TagType.AsEnum<TEnum>()`.
- **IL2071** (`SchemaTypes.cs`, `ComponentIndexUtils.cs`,
  `RelationTypeUtils.cs`): the `MakeGenericMethod` / `MakeGenericType` calls
  take a `System.Type` whose constructor the trimmer cannot see. An annotation
  cannot reach it: the types come from `Assembly.GetTypes()` or
  `Type.GenericTypeArguments`. The existing upstream suppressions on these
  methods gain IL2071 with the reason it is safe: on NativeAOT every such type
  was registered through `NativeAOT.Register*<T>()`, whose call instantiates
  the same generic code with `T`; the reflection path runs only when dynamic
  code is supported.
