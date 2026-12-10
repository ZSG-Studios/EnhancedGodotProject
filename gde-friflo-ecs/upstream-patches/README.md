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

## 0002-register-types-without-reflection.patch

Rewrites how component, relation, tag and script types become schema types,
so that no `System.Type` taken from `Assembly.GetTypes()` or
`Type.GenericTypeArguments` reaches a generic instantiation the trimmer cannot
see (IL2071). It adds no suppression.

- **Factories** (new `Base/SchemaTypeFactory.cs`): every registered type
  carries a `SchemaTypeFactory`: `ComponentFactory<T>`,
  `IndexedComponentFactory<T>`, `RelationFactory<T>`, `TagFactory<T>` or
  `ScriptFactory<T>`. Each `NativeAOT.Register...<T>()` creates its factory in
  generic code, together with the index or relation type and a delegate that
  creates the index or the relations. `SchemaTypes` creates every schema type
  through its factory, with no `MakeGenericMethod`, and asks the factory
  whether a type is indexed when it orders indexed types first.
- **Index and relation creation** (`ComponentIndexUtils.cs`,
  `AbstractEntityRelations.cs`): `ComponentType` keeps the creation delegate.
  It replaces the constructor reflection and the two NativeAOT side
  dictionaries.
- **Reflection path** (`AssemblyLoader.cs`, `SchemaUtils.cs`,
  `ComponentIndexUtils.cs`, `RelationTypeUtils.cs`): types in the loaded
  assemblies are found as before. The methods that do it are now marked
  `[RequiresUnreferencedCode]` and `[RequiresDynamicCode]`, and the upstream
  `UnconditionalSuppressMessage` attributes they carried (IL2026, IL2055,
  IL2065, IL2070, IL2080 and IL3050) are removed. The path runs only behind
  `SchemaUtils.IsReflectionRegistrationSupported`, a feature guard for both
  attributes (`[FeatureGuard]`, with `[FeatureSwitchDefinition]`
  `Friflo.Engine.ECS.RegisterTypesByReflection`). The guard is false without
  dynamic code. Like the feature guards in the .NET libraries, it is an
  auto-property that reads the switch once; the trimmer replaces it with the
  switch value an app sets, so a trimmed app that is not NativeAOT sets the
  switch to false. `TrimmingAttributes.cs` gains polyfills of the two .NET 9
  attributes for older targets.
- **Behaviour**: unchanged where dynamic code is supported. On NativeAOT, an
  indexed component registered with `RegisterComponent<T>()` instead of
  `RegisterIndexedComponent...<T, TValue>()` now throws when it is
  registered, not when its index is first used. An app can turn reflection
  registration off with the runtime switch above and register its types with
  `NativeAOT` instead.
- **Public API**: unchanged, except that the type parameter of
  `NativeAOT.RegisterComponent<T>()` is annotated
  `[DynamicallyAccessedMembers(Interfaces)]`, so that it can recognize an
  indexed component. Callers that pass a concrete type see no difference.

Upstream suppressions that do not concern registration stay as they are
(`CopyScriptUtils`, `CopyValueUtils`, `SchemaType`, `ScriptType`,
`MemberPath`, `IndexedValueUtils`, `RelationUtils`, `Relations`).

## 0003-remove-child-node-without-adding-tree-node.patch

`EntityStore.RemoveChildNode` (`Entity/Store/NodeTree.cs`) removes a deleted
entity's id from its parent's child list. It reached the parent's `TreeNode`
through `GetTreeNodeRef`, which adds a `TreeNode` component to an entity that
has none and dereferences the entity's archetype. When the tree invariant was
broken (the parent id names an entity that does not exist, or a parent with
no `TreeNode`), deleting the child therefore failed with a
`NullReferenceException`, or changed the parent's archetype in the middle of a
delete, instead of reporting the broken invariant. It now reads the parent's
`TreeNode` without adding one and throws the invariant's
`InvalidOperationException` in all three cases. A parent that lists the
child always has a `TreeNode`, so the normal path is unchanged.

## tests/

Patches to Friflo's own test projects. The product build does not export the
test projects and applies only the patches at the top of this folder; the
test gates apply these after them, to a copy that also holds `src/Tests*`.

- `0001-run-delete-entity-invariant-test.patch`: removes
  `[Ignore("check EntityStore.RemoveChildNode()")]` from
  `Tests-internal/ECS/Test_EntityStore.cs`, so that
  `Test_EntityStore_DeleteEntity` runs. It covers the invariant check that
  patch 0003 fixed.
