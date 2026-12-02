# Enhanced Godot Project (EGP)

Signal Recovery is the C# game that opens from this Godot project. Drive a
salvage rover to three relay stations and bring the recovered cores back to the
landing pad. [Controls and multiplayer launch instructions](demos/egp_demo/README.md) ·
[Godot scene](demos/egp_demo/egp_demo.tscn)

## Set up on Windows x64

Use the workspace's Godot 4.8 Mono editor and matching Godot.NET.Sdk
(4.8.0-rc), .NET 10, and PowerShell 7.2 or later. The project obtains its SDK
from the workspace engine's package feed through `NuGet.Config`. Run these
commands from the workspace root after building the editor and SDK.

~~~powershell
.\egp-tools\build-gdext.bat base debug
.\egp-tools\initialize-gde-import.ps1 -ProjectPath .\egp-project
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path .\egp-project --import
dotnet build .\egp-project\egp-project.csproj --nologo
~~~

Run the initializer before importing after installing addons or clearing
`.godot`. Close any editor using the project while performing that setup.

## Launch

Open `egp-project/project.godot` in the matching editor and press **F5**,
or start the configured main scene from the workspace root.

~~~powershell
.\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --path .\egp-project
~~~

The base installs Box2D, Box3D, Friflo ECS, LiteNet and the compatibility
layers, LimboAI, and Opus. Install the optional features with
`egp-tools/build-gdext.bat all debug`. See the
[extension tracker](../egp-tools/egp-extension-upstream.md) for integration
details and the [validation guide](../egp-validation/README.md) for testing.
