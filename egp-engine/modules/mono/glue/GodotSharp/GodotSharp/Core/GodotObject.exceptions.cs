using System;
using System.Globalization;
using System.Text;

#nullable enable

namespace Godot
{
    public partial class GodotObject
    {
        /// <summary>
        /// The exception thrown when a native engine member that a binding needs does not exist.
        /// </summary>
        public class NativeMemberNotFoundException : Exception
        {
            /// <summary>
            /// Creates the exception with the default message.
            /// </summary>
            public NativeMemberNotFoundException()
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/>.
            /// </summary>
            public NativeMemberNotFoundException(string? message) : base(message)
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> and the exception <paramref name="innerException"/> that caused it.
            /// </summary>
            public NativeMemberNotFoundException(string? message, Exception? innerException)
                : base(message, innerException)
            {
            }
        }

        /// <summary>
        /// The exception thrown when the native constructor of an engine class cannot be found.
        /// </summary>
        public class NativeConstructorNotFoundException : NativeMemberNotFoundException
        {
            private readonly string? _nativeClassName;

            private const string NativeConstructorNotFoundMessage = "Unable to find the native constructor.";

            /// <summary>
            /// Creates the exception with the default message.
            /// </summary>
            public NativeConstructorNotFoundException()
                : base(NativeConstructorNotFoundMessage)
            {
            }

            /// <summary>
            /// Creates the exception with the default message for the class <paramref name="nativeClassName"/>.
            /// </summary>
            public NativeConstructorNotFoundException(string? nativeClassName)
                : this(NativeConstructorNotFoundMessage, nativeClassName)
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> and the exception <paramref name="innerException"/> that caused it.
            /// </summary>
            public NativeConstructorNotFoundException(string? message, Exception? innerException)
                : base(message, innerException)
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> for the class <paramref name="nativeClassName"/>.
            /// </summary>
            public NativeConstructorNotFoundException(string? message, string? nativeClassName)
                : base(message)
            {
                _nativeClassName = nativeClassName;
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> for the class <paramref name="nativeClassName"/>, caused by <paramref name="innerException"/>.
            /// </summary>
            public NativeConstructorNotFoundException(string? message, string? nativeClassName, Exception? innerException)
                : base(message, innerException)
            {
                _nativeClassName = nativeClassName;
            }

            /// <summary>
            /// The message, or the default message if none was given, followed by the class name if one was given.
            /// </summary>
            public override string Message
            {
                get
                {
                    StringBuilder sb;
                    if (string.IsNullOrEmpty(base.Message))
                    {
                        sb = new(NativeConstructorNotFoundMessage);
                    }
                    else
                    {
                        sb = new(base.Message);
                    }

                    if (!string.IsNullOrEmpty(_nativeClassName))
                    {
                        sb.Append(CultureInfo.InvariantCulture, $" (Method '{_nativeClassName}')");
                    }

                    return sb.ToString();
                }
            }
        }

        /// <summary>
        /// The exception thrown when the native method bind of an engine method cannot be found.
        /// </summary>
        public class NativeMethodBindNotFoundException : NativeMemberNotFoundException
        {
            private readonly string? _nativeMethodName;

            private const string NativeMethodBindNotFoundMessage = "Unable to find the native method bind.";

            /// <summary>
            /// Creates the exception with the default message.
            /// </summary>
            public NativeMethodBindNotFoundException()
                : base(NativeMethodBindNotFoundMessage)
            {
            }

            /// <summary>
            /// Creates the exception with the default message for the method <paramref name="nativeMethodName"/>.
            /// </summary>
            public NativeMethodBindNotFoundException(string? nativeMethodName)
                : this(NativeMethodBindNotFoundMessage, nativeMethodName)
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> and the exception <paramref name="innerException"/> that caused it.
            /// </summary>
            public NativeMethodBindNotFoundException(string? message, Exception? innerException)
                : base(message, innerException)
            {
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> for the method <paramref name="nativeMethodName"/>.
            /// </summary>
            public NativeMethodBindNotFoundException(string? message, string? nativeMethodName)
                : base(message)
            {
                _nativeMethodName = nativeMethodName;
            }

            /// <summary>
            /// Creates the exception with <paramref name="message"/> for the method <paramref name="nativeMethodName"/>, caused by <paramref name="innerException"/>.
            /// </summary>
            public NativeMethodBindNotFoundException(string? message, string? nativeMethodName, Exception? innerException)
                : base(message, innerException)
            {
                _nativeMethodName = nativeMethodName;
            }

            /// <summary>
            /// The message, or the default message if none was given, followed by the method name if one was given.
            /// </summary>
            public override string Message
            {
                get
                {
                    StringBuilder sb;
                    if (string.IsNullOrEmpty(base.Message))
                    {
                        sb = new(NativeMethodBindNotFoundMessage);
                    }
                    else
                    {
                        sb = new(base.Message);
                    }

                    if (!string.IsNullOrEmpty(_nativeMethodName))
                    {
                        sb.Append(CultureInfo.InvariantCulture, $" (Method '{_nativeMethodName}')");
                    }

                    return sb.ToString();
                }
            }
        }
    }
}
