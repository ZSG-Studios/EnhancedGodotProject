using System.Collections.Generic;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace Godot.SourceGenerators
{
    /// <summary>
    /// Decides whether a member that the generators declare in a script class (MethodName, GodotInternal,
    /// GetGodotMethodList, a cached name inside MethodName, ...) hides an inherited member, so that the
    /// generated declaration carries the <c>new</c> modifier exactly when C# requires it.
    /// Base classes from referenced assemblies show their generated members in metadata. A base script class
    /// compiled in this project does not: generators cannot see each other's output, so for such a base the
    /// members the generators will declare are predicted from its source with the selection the generators use.
    /// </summary>
    internal sealed class InheritedMemberLookup
    {
        private readonly GeneratorExecutionContext _context;
        private readonly MarshalUtils.TypeCache _typeCache;

        private readonly Dictionary<INamedTypeSymbol, GeneratedMembers> _predicted =
            new(SymbolEqualityComparer.Default);

        public InheritedMemberLookup(GeneratorExecutionContext context, MarshalUtils.TypeCache typeCache)
        {
            _context = context;
            _typeCache = typeCache;
        }

        /// <summary>
        /// Returns <c>"new "</c> when a member named <paramref name="memberName"/> declared in
        /// <paramref name="symbol"/> hides an inherited member, otherwise an empty string.
        /// </summary>
        public string NewModifier(INamedTypeSymbol symbol, string memberName)
            => HidesMember(symbol, memberName) ? "new " : string.Empty;

        /// <summary>
        /// Returns <c>"new "</c> when a member named <paramref name="memberName"/> declared in the nested class
        /// <paramref name="nestedTypeName"/> of <paramref name="symbol"/> (which derives from the nested class of the
        /// same name in the base class) hides an inherited member, otherwise an empty string.
        /// </summary>
        public string NewModifierInNested(INamedTypeSymbol symbol, string nestedTypeName, string memberName)
            => HidesNestedMember(symbol, nestedTypeName, memberName) ? "new " : string.Empty;

        private bool HidesMember(INamedTypeSymbol symbol, string memberName)
        {
            for (var baseType = symbol.BaseType; baseType != null; baseType = baseType.BaseType)
            {
                bool inSource = IsInSource(baseType);

                if (baseType.GetMembers(memberName).Any(m => IsAccessibleFromDerived(m, inSource)))
                    return true;

                if (inSource && IsGeneratedScriptClass(baseType) &&
                    GetPredicted(baseType.OriginalDefinition).TopLevel.Contains(memberName))
                    return true;
            }

            return false;
        }

        private bool HidesNestedMember(INamedTypeSymbol symbol, string nestedTypeName, string memberName)
        {
            for (var baseType = symbol.BaseType; baseType != null; baseType = baseType.BaseType)
            {
                bool inSource = IsInSource(baseType);

                foreach (var nestedType in baseType.GetTypeMembers(nestedTypeName))
                {
                    if (IsAccessibleFromDerived(nestedType, inSource) &&
                        nestedType.GetMembers(memberName).Any(m => IsAccessibleFromDerived(m, inSource)))
                        return true;
                }

                if (inSource && IsGeneratedScriptClass(baseType) &&
                    GetPredicted(baseType.OriginalDefinition).Nested.TryGetValue(nestedTypeName, out var names) &&
                    names.Contains(memberName))
                    return true;
            }

            // Every nested name class derives in the end from System.Object, whose members (ToString,
            // GetHashCode, ...) a cached name of the same spelling hides as well.
            return _context.Compilation.GetSpecialType(SpecialType.System_Object)
                .GetMembers(memberName).Any(m => IsAccessibleFromDerived(m, inSource: false));
        }

        private static bool IsInSource(INamedTypeSymbol type)
            => type.OriginalDefinition.DeclaringSyntaxReferences.Length > 0;

        // A member declared in this project is visible to derived classes in it unless it is private.
        // A member from another assembly is visible only if it is public or protected.
        private static bool IsAccessibleFromDerived(ISymbol member, bool inSource)
            => member.DeclaredAccessibility switch
            {
                Accessibility.NotApplicable or Accessibility.Private => false,
                Accessibility.Internal or Accessibility.ProtectedAndInternal => inSource,
                _ => true,
            };

        // The same selection the generators apply: a partial class, inside partial classes, deriving from GodotObject.
        private static bool IsGeneratedScriptClass(INamedTypeSymbol type)
        {
            var definition = type.OriginalDefinition;

            if (definition.BaseType == null ||
                !definition.BaseType.InheritsFrom("GodotSharp", GodotClasses.GodotObject))
                return false;

            return definition.DeclaringSyntaxReferences
                .Select(r => r.GetSyntax())
                .OfType<ClassDeclarationSyntax>()
                .Any(cds => cds.IsPartial() && (!cds.IsNested() || cds.AreAllOuterTypesPartial(out _)));
        }

        // Takes the generic definition (Box<T>), which is what the generators run on. A constructed base such as
        // Box<int> would register members of type T that the definition does not, because T is not a Variant type.
        private GeneratedMembers GetPredicted(INamedTypeSymbol type)
        {
            if (_predicted.TryGetValue(type, out var predicted))
                return predicted;

            predicted = new GeneratedMembers();

            bool methods = !_context.IsGodotSourceGeneratorDisabled("ScriptMethods");
            bool properties = !_context.IsGodotSourceGeneratorDisabled("ScriptProperties");
            bool signals = !_context.IsGodotSourceGeneratorDisabled("ScriptSignals");
            bool defaultValues = !_context.IsGodotSourceGeneratorDisabled("ScriptPropertyDefVal");
            bool trampolineDispatch = !_context.IsGodotSourceGeneratorDisabled("TrampolineCollectorDispatch");

            if (methods)
            {
                var methodNames = new HashSet<string>(
                    ScriptMethodsGenerator.GetGodotClassMethods(type, _typeCache).Select(m => m.Method.Name));
                predicted.TopLevel.Add(GodotClassMemberNames.MethodName);
                predicted.TopLevel.Add(GodotClassMemberNames.GodotInternal);
                if (methodNames.Count > 0)
                    predicted.TopLevel.Add(GodotClassMemberNames.GetGodotMethodList);
                predicted.Nested[GodotClassMemberNames.MethodName] = methodNames;
            }

            if (properties)
            {
                var (godotProperties, godotFields) =
                    ScriptPropertiesGenerator.GetGodotClassPropertiesAndFields(type, _typeCache);
                var propertyNames = new HashSet<string>(
                    godotProperties.Select(p => p.PropertySymbol.Name)
                        .Concat(godotFields.Select(f => f.FieldSymbol.Name)));
                predicted.TopLevel.Add(GodotClassMemberNames.PropertyName);
                predicted.TopLevel.Add(GodotClassMemberNames.GodotInternal);
                if (propertyNames.Count > 0)
                    predicted.TopLevel.Add(GodotClassMemberNames.GetGodotPropertyList);
                predicted.Nested[GodotClassMemberNames.PropertyName] = propertyNames;
            }

            if (signals)
            {
                var signalNames = new HashSet<string>(ScriptSignalsGenerator.GetGodotClassSignalNames(type, _typeCache));
                predicted.TopLevel.Add(GodotClassMemberNames.SignalName);
                predicted.TopLevel.Add(GodotClassMemberNames.GodotInternal);
                if (signalNames.Count > 0)
                    predicted.TopLevel.Add(GodotClassMemberNames.GetGodotSignalList);
                predicted.Nested[GodotClassMemberNames.SignalName] = signalNames;
            }

            if (defaultValues && ScriptPropertyDefValGenerator.HasExportedMembers(type))
                predicted.TopLevel.Add(GodotClassMemberNames.GetGodotPropertyDefaultValues);

            if (trampolineDispatch)
                predicted.TopLevel.Add(GodotClassMemberNames.GodotInternal);

            _predicted.Add(type, predicted);
            return predicted;
        }

        private sealed class GeneratedMembers
        {
            public HashSet<string> TopLevel { get; } = new();
            public Dictionary<string, HashSet<string>> Nested { get; } = new();
        }
    }

    /// <summary>
    /// Names of the members the generators declare in every script class.
    /// </summary>
    internal static class GodotClassMemberNames
    {
        public const string MethodName = "MethodName";
        public const string PropertyName = "PropertyName";
        public const string SignalName = "SignalName";
        public const string GodotInternal = "GodotInternal";
        public const string GetGodotMethodList = "GetGodotMethodList";
        public const string GetGodotPropertyList = "GetGodotPropertyList";
        public const string GetGodotSignalList = "GetGodotSignalList";
        public const string GetGodotPropertyDefaultValues = "GetGodotPropertyDefaultValues";
    }
}
