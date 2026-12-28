using System;
using Godot;
using GodotTools.Build;
using GodotTools.Internals;
using JetBrains.Annotations;

namespace GodotTools
{
    public partial class HotReloadAssemblyWatcher : Node
    {
        private Timer? _watchTimer;

        // Created in _Ready.
        private Timer WatchTimer => _watchTimer ?? throw new InvalidOperationException("_watchTimer used before _Ready");

        public override void _Notification(int what)
        {
            if (what == Node.NotificationWMWindowFocusIn)
            {
                RestartTimer();

                if (Internal.IsAssembliesReloadingNeeded())
                {
                    BuildManager.UpdateLastValidBuildDateTime();
                    Internal.ReloadAssemblies();
                }
            }
        }

        private void TimerTimeout()
        {
            if (Internal.IsAssembliesReloadingNeeded())
            {
                BuildManager.UpdateLastValidBuildDateTime();
                Internal.ReloadAssemblies();
            }
        }

        [UsedImplicitly]
        public void RestartTimer()
        {
            WatchTimer.Stop();
            WatchTimer.Start();
        }

        public override void _Ready()
        {
            base._Ready();

            var watchTimer = new Timer
            {
                OneShot = false,
                WaitTime = 0.5f
            };
            _watchTimer = watchTimer;
            watchTimer.Timeout += TimerTimeout;
            AddChild(watchTimer);
            watchTimer.Start();
        }
    }
}
