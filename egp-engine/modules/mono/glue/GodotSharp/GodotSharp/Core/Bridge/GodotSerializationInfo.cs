using System;
using System.Diagnostics.CodeAnalysis;
using Godot.NativeInterop;

namespace Godot.Bridge;

/// <summary>
/// Holds the state of a script instance while its assembly reloads: property values and signal event delegates, by name.
/// </summary>
public sealed class GodotSerializationInfo : IDisposable
{
    private readonly Collections.Dictionary _properties;
    private readonly Collections.Dictionary _signalEvents;

    /// <summary>
    /// Releases the stored state.
    /// </summary>
    public void Dispose()
    {
        _properties?.Dispose();
        _signalEvents?.Dispose();

        GC.SuppressFinalize(this);
    }

    private GodotSerializationInfo(in GodotDictionary properties, in GodotDictionary signalEvents)
    {
        _properties = Collections.Dictionary.CreateTakingOwnershipOfDisposableValue(properties);
        _signalEvents = Collections.Dictionary.CreateTakingOwnershipOfDisposableValue(signalEvents);
    }

    internal static GodotSerializationInfo CreateCopyingBorrowed(
        in GodotDictionary properties, in GodotDictionary signalEvents)
    {
        return new(NativeFuncs.DictionaryNewCopy(properties),
            NativeFuncs.DictionaryNewCopy(signalEvents));
    }

    /// <summary>
    /// Stores <paramref name="value"/> as the property <paramref name="name"/>.
    /// </summary>
    public void AddProperty(StringName name, Variant value)
    {
        _properties[name] = value;
    }

    /// <summary>
    /// Gets the stored value of property <paramref name="name"/>; returns whether one was stored.
    /// </summary>
    public bool TryGetProperty(StringName name, out Variant value)
    {
        return _properties.TryGetValue(name, out value);
    }

    /// <summary>
    /// Stores <paramref name="eventDelegate"/> for the signal event <paramref name="name"/>, if the delegate can be serialized; otherwise it is skipped (reported in verbose output).
    /// </summary>
    public void AddSignalEventDelegate(StringName name, Delegate eventDelegate)
    {
        var serializedData = new Collections.Array();

        if (DelegateUtils.TrySerializeDelegate(eventDelegate, serializedData))
        {
            _signalEvents[name] = serializedData;
        }
        else if (OS.IsStdOutVerbose())
        {
            Console.WriteLine($"Failed to serialize event signal delegate: {name}");
        }
    }

    /// <summary>
    /// Gets the stored delegate of signal event <paramref name="name"/> as <typeparamref name="T"/>; returns whether one
    /// was stored and could be restored as that type.
    /// </summary>
    public bool TryGetSignalEventDelegate<T>(StringName name, [MaybeNullWhen(false)] out T value)
        where T : Delegate
    {
        if (_signalEvents.TryGetValue(name, out Variant serializedData))
        {
            if (DelegateUtils.TryDeserializeDelegate(serializedData.AsGodotArray(), out var eventDelegate))
            {
                value = eventDelegate as T;

                if (value == null)
                {
                    Console.WriteLine($"Cannot cast the deserialized event signal delegate: {name}. " +
                                      $"Expected '{typeof(T).FullName}'; got '{eventDelegate.GetType().FullName}'.");
                    return false;
                }

                return true;
            }
            else if (OS.IsStdOutVerbose())
            {
                Console.WriteLine($"Failed to deserialize event signal delegate: {name}");
            }

            value = null;
            return false;
        }

        value = null;
        return false;
    }
}
