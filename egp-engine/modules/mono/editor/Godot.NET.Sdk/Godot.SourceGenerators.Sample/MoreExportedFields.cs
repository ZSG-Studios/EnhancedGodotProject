using System;

namespace Godot.SourceGenerators.Sample
{
    // We split the definition of ExportedFields to verify properties work across multiple files.
    public partial class ExportedFields : GodotObject
    {
        // Note we use Array and not System.Array. This tests the generated namespace qualification.
        [Export] private Int64[] _fieldEmptyInt64Array = Array.Empty<Int64>();
    }
}
