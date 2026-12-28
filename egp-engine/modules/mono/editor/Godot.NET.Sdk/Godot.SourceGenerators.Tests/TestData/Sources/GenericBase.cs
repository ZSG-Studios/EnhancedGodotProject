using Godot;

public partial class GenericBox<T> : Node
{
    // T is not a Variant type, so GenericBox<T> registers no properties, even though Value would be one for int.
    public T Value { get; set; }
}

public partial class IntBox : GenericBox<int>
{
    public int Count { get; set; }
}
