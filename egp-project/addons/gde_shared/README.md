# Shared addon C# bindings

`csharp/GdeGenerated.cs` holds the C# wrapper classes for the EGP addons. It is generated: `xmake build egp-addon-bindings` writes it into the install prefix from the editor's extension API dump, once per build mode, and the addon packages ship that generated file.

The copy committed here is the Debug output, kept as a reference. Debug is the superset: it also contains editor-only classes such as `BehaviorTreeView`, which a Release build leaves out. Do not edit the file by hand; regenerate it instead.
