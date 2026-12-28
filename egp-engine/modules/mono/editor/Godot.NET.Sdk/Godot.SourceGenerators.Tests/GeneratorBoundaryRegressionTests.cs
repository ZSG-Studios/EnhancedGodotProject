using System;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using Microsoft.CodeAnalysis.Text;
using Xunit;

namespace Godot.SourceGenerators.Tests;

public class GeneratorBoundaryRegressionTests
{
    [Theory]
    [InlineData("plain", "plain")]
    [InlineData("a\"b", "a\\\"b")]
    [InlineData("a\nb", "a\\nb")]
    public async Task ScriptPathPreservesLiteralValue(string directory, string escapedDirectory)
    {
        // Quotes and newlines are valid Linux directory characters. Roslyn also
        // accepts these syntax-tree paths without creating filesystem entries.
        var verifier = CSharpSourceGeneratorVerifier<ScriptPathAttributeGenerator>.MakeVerifier(
            Array.Empty<string>(), Array.Empty<string>());
        verifier.TestState.Sources.Add((
            Path.Combine(Constants.ExecutingAssemblyPath, directory, "Foo.cs"),
            SourceText.From("public partial class Foo : Godot.Node {}", Encoding.UTF8)));
        verifier.TestState.GeneratedSources.Add((
            Path.Combine("Godot.SourceGenerators", "Godot.SourceGenerators.ScriptPathAttributeGenerator", "Foo_ScriptPath.generated.cs"),
            SourceText.From($"using Godot;\n[ScriptPathAttribute(\"res://{escapedDirectory}/Foo.cs\")]\npartial class Foo\n{{\n}}\n", Encoding.UTF8)));
        verifier.TestState.GeneratedSources.Add((
            Path.Combine("Godot.SourceGenerators", "Godot.SourceGenerators.ScriptPathAttributeGenerator", "AssemblyScriptTypes.generated.cs"),
            SourceText.From("[assembly:Godot.AssemblyHasScriptsAttribute(new System.Type[] {typeof(global::Foo)})]\n", Encoding.UTF8)));
        await verifier.RunAsync();
    }

    [Theory]
    [InlineData("GodotSourceGenerators", "disabled")]
    [InlineData("GodotDisabledSourceGenerators", "TrampolineCollectorDispatch")]
    public async Task DispatcherHonorsDisableProperties(string property, string value)
    {
        var verifier = new CSharpSourceGeneratorVerifier<TrampolineCollectorDispatchGenerator>.Test();
        verifier.TestState.Sources.Add("public partial class Foo : Godot.Node {}");
        verifier.TestState.AnalyzerConfigFiles.Add(("/.globalconfig",
            $"is_global = true\nbuild_property.{property} = {value}\n"));
        // No generated source is expected; the predecessor emits the dispatcher.
        await verifier.RunAsync();
    }
}
