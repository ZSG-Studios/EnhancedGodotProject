# Signal Recovery swarm acceptance

The dedicated test fills 249 bot seats before a real Signal Recovery client joins seat 0. Each bot has its own LiteNetLib UDP socket and server-visible relay endpoint. One .NET process polls all bots and relays. Use a game package built for the current swarm protocol.

## Run on a network-approved test machine

Pass the matching Windows console executable. The runner starts a dedicated host on an ephemeral IPv4 loopback port, launches the bots, then starts the real Godot client through its own proxy.

~~~powershell
.\egp-validation\signal-recovery\swarm\Invoke-SignalRecoverySwarm.ps1 -GameExecutable 'D:\test\signal-recovery.console.exe'
~~~

Add `-Mode Listen` to test a listen host. It supplies the human seat itself and uses no separate human UDP proxy.

To attach to a host started by another launcher, launch it with `--demo-swarm --demo-dedicated=0 --demo-swarm-report` and a unique `--log-file`. Start the bot runner with that log path. Attach mode leaves the external host and client processes alone.

~~~powershell
.\egp-validation\signal-recovery\swarm\Invoke-SignalRecoverySwarm.ps1 -AttachHostLog 'D:\test\host.engine.log' -RunDirectory '.egp-data/logs/signal-swarm/interactive-1' -HoldAtCapacity
~~~

Wait for `saturated.json` in the run directory. Launch the real client with `--demo-swarm --demo-join=HUMAN_PROXY_PORT` using the file’s `humanProxyPort`. Its `hostPort` records the server’s actual bind. The earlier `human-proxy-ready.json` records both ports and the human profile. `-HoldAtCapacity` keeps all 249 bots and the human relay active after the acceptance receipt in the run directory. It skips churn by default so the seats stay occupied during play. Pass a positive churn count to test disconnect and rejoin before the hold. Create the cancel-bots file to drain the fleet and record cleanup, or press Ctrl+C to stop the runner. In finite attach mode, KeepHumanProxy keeps only the human relay after bot cleanup.
## Checks and metrics

- All 249 bots must have unique assigned transport IDs, local UDP ports, and server-visible UDP relay ports. Their own authoritative positions must move. A seat-250 bot challenge must leave the admitted fleet intact.
- A complete authoritative frame must include the human and all 249 bots. The host must report 250 occupied seats, input from all 249 bots, and at least 32,768 ECS entities.
- By default, 16 bots disconnect and rejoin. A new complete frame must omit those seats before they reconnect. After bot shutdown, the host must report zero bots and one occupied human seat.
- The average profile has 23 ms one-way delay, ±4 ms jitter, and 0.5% datagram loss. The 25 impaired bots get 95 ms one-way delay, ±22 ms jitter, and 4% datagram loss. The separate human relay uses the average profile. Both directions use independent seeded decisions. The seed defaults to 1729.
- `summary.json` records host telemetry, both ports, and per-cohort datagrams offered, dropped, forwarded and abandoned at shutdown. Bot RTT uses LiteNetLib `RoundTripTime`. The game client can report its own RTT using `--demo-swarm-report`.

For a socket-free build and protocol check, run the script with `-SelfTest`.

## Run the bots on a second machine

Start the dedicated host on the PC with `--demo-swarm --demo-dedicated=PORT --demo-bind=PC_IPV4 --demo-swarm-report`. The server must be reachable from the laptop on that IPv4 address and UDP port.

From the workspace root, publish a single managed payload for Windows or Linux on x64 or ARM64. Use the .NET 10 SDK to build, and the .NET 10 runtime for the laptop’s own OS and architecture to run. Supply the installed EGP game’s `LiteNetLib.dll` if building from a copy without its `egp-project/addons` tree.

~~~text
dotnet publish egp-validation/signal-recovery/swarm/SignalRecoverySwarm.csproj -c Release --artifacts-path .egp-data/build/validation/signal-swarm-lan -o .egp-data/build/validation/signal-swarm-lan/portable --self-contained false -p:UseAppHost=false -p:NuGetAudit=false
~~~

Transfer the complete `portable` directory to the laptop. From that directory, replace `PC_IPV4` and `PORT` with the PC address and actual dedicated host port.

~~~text
dotnet SignalRecoverySwarm.dll --host PC_IPV4 --port PORT --bots 249 --impaired 25 --with-human --hold-at-capacity --churn 0
~~~

The runner picks the outbound IPv4 interface using the laptop’s routing table. Add `--bind LAPTOP_IPV4` to use a specific local LAN interface. Each bot still connects only to its own laptop loopback relay. The server-facing socket binds separately on the selected LAN address, and the relay accepts replies only from the configured PC address and UDP port. On Linux, allow at least 1,024 open files for the three sockets per bot and process overhead.

After the laptop prints `EGP_SWARM_SATURATED`, launch the graphical client **on the PC** with `--demo-swarm --demo-join=PORT --demo-connect=PC_IPV4 --demo-swarm-report`. The PC client connects directly to the PC’s LAN-bound server and uses its reserved human seat. The laptop prints `EGP_SWARM_HOLDING` at acceptance. Stop the bots with Ctrl+C, or add `--cancel-file PATH` and create that file to drain them.

Run `dotnet SignalRecoverySwarm.dll --self-test` on either machine to verify the copied payload without opening sockets.
