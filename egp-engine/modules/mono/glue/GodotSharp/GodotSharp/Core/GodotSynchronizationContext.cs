using System;
using System.Collections.Concurrent;
using System.Threading;
using System.Threading.Tasks;

namespace Godot
{
    /// <summary>
    /// A synchronization context that queues callbacks and runs them on the main thread when <see cref="ExecutePendingContinuations"/> is called.
    /// </summary>
    public sealed class GodotSynchronizationContext : SynchronizationContext, IDisposable
    {
        private readonly ConcurrentQueue<(SendOrPostCallback Callback, object State)> _queue = new();

        /// <summary>
        /// Runs <paramref name="d"/> with <paramref name="state"/> on this context and waits for it to finish. On this context it runs at once; from another thread it is queued and the caller blocks.
        /// </summary>
        public override void Send(SendOrPostCallback d, object state)
        {
            // Shortcut if we're already on this context
            // Also necessary to avoid a deadlock, since Send is blocking
            if (Current == this)
            {
                d(state);
                return;
            }

            var source = new TaskCompletionSource();

            _queue.Enqueue((st =>
            {
                try
                {
                    d(st);
                }
                finally
                {
                    source.SetResult();
                }
            }, state));

            source.Task.Wait();
        }

        /// <summary>
        /// Queues <paramref name="d"/> with <paramref name="state"/> to run on this context, without waiting.
        /// </summary>
        public override void Post(SendOrPostCallback d, object state)
        {
            _queue.Enqueue((d, state));
        }

        /// <summary>
        /// Calls the Key method on each workItem object in the _queue to activate their callbacks.
        /// </summary>
        public void ExecutePendingContinuations()
        {
            while (_queue.TryDequeue(out var workItem))
            {
                workItem.Callback(workItem.State);
            }
        }

        /// <summary>
        /// Releases the queue. Callbacks still queued are not run.
        /// </summary>
        public void Dispose()
        {
        }
    }
}
