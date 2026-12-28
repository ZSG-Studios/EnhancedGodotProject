using System.Threading.Tasks;
using Xunit;

namespace Godot.SourceGenerators.Tests;

public class ScriptMethodsGeneratorTests
{
    [Fact]
    public async Task Methods()
    {
        await CSharpSourceGeneratorVerifier<ScriptMethodsGenerator>.Verify(
            "Methods.cs",
            "Methods_ScriptMethods.generated.cs"
        );
    }

    [Fact]
    public async Task ObjectMemberNames()
    {
        // The cached names 'Equals', 'ToString' and 'GetHashCode' hide the System.Object members the generated
        // MethodName class inherits, so they take 'new'. ToString and GetHashCode are overrides.
        await CSharpSourceGeneratorVerifier<ScriptMethodsGenerator>.Verify(
            "ObjectMemberNames.cs",
            "ObjectMemberNames_ScriptMethods.generated.cs"
        );
    }

    [Fact]
    public async Task CovariantReturnUsesOverriddenReturnTypeInTrampoline()
    {
        await CSharpSourceGeneratorVerifier<ScriptMethodsGenerator>.Verify(
            "CovariantReturnCallback.cs",
            "CovariantReturnCallback_ScriptMethods.generated.cs"
        );
    }

    [Fact]
    public async Task ScriptBoilerplate()
    {
        await CSharpSourceGeneratorVerifier<ScriptMethodsGenerator>.Verify(
            "ScriptBoilerplate.cs",
            "ScriptBoilerplate_ScriptMethods.generated.cs", "OuterClass.NestedClass_ScriptMethods.generated.cs"
        );
    }
}
