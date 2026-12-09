# Signal Recovery swarm acceptance

The dedicated test fills 249 bot seats before a real Signal Recovery client joins seat 0. Each bot has its own LiteNetLib UDP socket and server-visible relay endpoint. One .NET process polls all bots and relays. Use a game package built for the current swarm protocol.

Current graphical clients use Vulkan Forward+ on Windows x64 or Linux x86_64.
CPU-only hosts and clients require both `--rendering-method dummy` and
`--rendering-driver dummy` with `--headless`. The current wrapper must be
checked for those flags before use; this README does not change its arguments.
All builds, imports, headless and socket workloads belong on the build host: native Windows for Windows checks and Fedora WSL2 for Linux checks. The GPU laptop remains socket-free, including loopback.
The portable bot instructions below describe fixture capability, not additional
qualified EGP product platforms or permission to run laptop socket workloads.

## Quick server loopback check

On the assigned native Windows or Fedora WSL2 runner on the build host, start from an already built and imported Signal Recovery scratch project. This command starts the real headless dedicated server and game client on ephemeral loopback ports, plus one bot on each of the average and impaired profiles. It verifies authoritative movement, the human seat, a bot disconnect/rejoin and final cleanup. Use the normal 249-bot route below for capacity acceptance. Run remote final testing only after the local scenario passes on the intended candidate.

~~~powershell
./egp-validation/signal-recovery/swarm/Invoke-SignalRecoverySwarm.ps1 -Quick -GameExecutable $matchingEditor -PreparedProject $scratchProject
~~~

## Run on the assigned build-host runner

For native Windows on the build host, pass the matching Windows console executable. The runner starts a dedicated host on an ephemeral IPv4 loopback port, launches the bots, then starts the real Godot client through its own proxy.

~~~powershell
.\egp-validation\signal-recovery\swarm\Invoke-SignalRecoverySwarm.ps1 -GameExecutable 'D:\test\signal-recovery.console.exe'
~~~

Add `-Mode Listen` to test a listen host. It supplies the human seat itself and uses no separate human UDP proxy.

To attach to a host started by another launcher, launch it with `--demo-swarm --demo-dedicated=0 --demo-swarm-report` and a unique `--log-file`. Start the bot runner with that log path. Attach mode leaves the external host and client processes alone.

~~~powershell
.\egp-validation\signal-recovery\swarm\Invoke-SignalRecoverySwarm.ps1 -AttachHostLog 'D:\test\host.engine.log' -RunDirectory '.egp-data/logs/signal-swarm/interactive-1' -HoldAtCapacity
~~~

Wait for `saturated.json` in the run directory. For an assigned interactive session on the approved network host, launch the real client with `--rendering-method forward_plus --rendering-driver vulkan -- --demo-swarm --demo-join=HUMAN_PROXY_PORT` using the file’s `humanProxyPort`. The loopback proxy is reachable only from the runner’s host. Keep GPU-laptop runs socket-free. Its `hostPort` records the server’s actual bind. The earlier `human-proxy-ready.json` records both ports and the human profile. `-HoldAtCapacity` keeps all 249 bots and the human relay active after the acceptance receipt in the run directory. It skips churn by default so the seats stay occupied during play. Pass a positive churn count to test disconnect and rejoin before the hold. Create the cancel-bots file to drain the fleet and record cleanup, or press Ctrl+C to stop the runner. In finite attach mode, KeepHumanProxy keeps only the human relay after bot cleanup.
## Checks and metrics

- All 249 bots must have unique assigned transport IDs, local UDP ports, and server-visible UDP relay ports. Their own authoritative positions must move. A seat-250 bot challenge must leave the admitted fleet intact.
- A complete authoritative frame must include the human and all 249 bots. The host must report 250 occupied seats, input from all 249 bots, and at least 32,768 ECS entities.
- By default, 16 bots disconnect and rejoin. A new complete frame must omit those seats before they reconnect. After bot shutdown, the host must report zero bots and one occupied human seat.
- The average profile has 23 ms one-way delay, ±4 ms jitter, and 0.5% datagram loss. The 25 impaired bots get 95 ms one-way delay, ±22 ms jitter, and 4% datagram loss. The separate human relay uses the average profile. Both directions use independent seeded decisions. The seed defaults to 1729.
- `summary.json` records host telemetry, both ports, and per-cohort datagrams offered, dropped, forwarded and abandoned at shutdown. Bot RTT uses LiteNetLib `RoundTripTime`. The game client can report its own RTT using `--demo-swarm-report`.

With `-PreparedProject`, the bot build uses that game’s `LiteNetLib.dll` and `DemoSwarmProtocol.cs`. `bot-inputs.json` records both paths and hashes. The build and socket-free self-test each have a 120-second setup deadline, configurable with `-SetupTimeoutSeconds`. The network workload has its own `-TimeoutSeconds`.

An owned dedicated run also requires the human client to report a decoded field frame with a server tick and the expected occupied seats. The final receipt records that observation, the exit and cleanup of each owned process, `phase=finished` and `cleanupComplete=true`. An attached external client has no captured client telemetry. Interactive receipts identify the active hold or human relay until cleanup finishes. An engine error or cleanup failure produces a failed receipt.

For a socket-free build and protocol check on the build host, run the script with `-SelfTest`.

## LAN fixture capability (separate host assignment)

The fixture can separate its authority, bot runner and human client. Current EGP build/headless/network checks still run on the build host; the commands below describe capability for a separately assigned network session. They do not authorize socket workloads on the Windows GPU host, a new host, or additional product platforms. Run the owned loopback check first on the intended candidate. Preserve existing firewall settings.

Before starting a LAN authority or human client, set `EGP_DEMO_PILOT_TOKEN` in each process environment to the same private random 32-byte value encoded as 64 hexadecimal characters. For example, an assigned PowerShell authority shell can generate it with:

~~~powershell
$env:EGP_DEMO_PILOT_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
~~~

Pass that same value privately to the assigned human-client environment; do not generate a second value there or put it in logs. This prerequisite is checked before transport creation. Bots use their existing connection protocol and do not need the pilot token. This is a trusted private LAN demo; transport encryption is outside its scope. See the [game instructions](../../../egp-project/demos/egp_demo/README.md#dedicated-250-player-field-test).

On the assigned authority host, start the matching console package with `--headless --rendering-method dummy --rendering-driver dummy -- --demo-swarm --demo-dedicated=PORT --demo-bind=AUTHORITY_IPV4 --demo-swarm-report`. Replace `AUTHORITY_IPV4` with a private RFC1918 IPv4 address assigned to that host, written in canonical dotted-decimal form: `10.0.0.0/8`, `172.16.0.0/12` or `192.168.0.0/16`. Public, loopback and link-local addresses, IPv6, hostnames and noncanonical spellings are rejected by the demo LAN selectors. Replace `PORT` with an owned available UDP port in 1–65535. Use the same actual address/port in bot and human commands. `--demo-dedicated=0` can instead allocate a port; read the actual `udpPort` from `EGP_SWARM` telemetry before connecting.

Publish the portable helper on the build host with the .NET 11 SDK; use the .NET 11 runtime on the assigned runner. Portable x64/ARM64 helper capability does not qualify EGP product platforms. Supply the installed matching game's `LiteNetLib.dll` if building from a copy without its `egp-project/addons` tree.

~~~text
dotnet publish egp-validation/signal-recovery/swarm/SignalRecoverySwarm.csproj -c Release --artifacts-path .egp-data/build/validation/signal-swarm-lan -o .egp-data/build/validation/signal-swarm-lan/portable --self-contained false -p:UseAppHost=false -p:NuGetAudit=false
~~~

Transfer the complete `portable` directory to the assigned bot runner. From that directory:

~~~text
dotnet SignalRecoverySwarm.dll --host AUTHORITY_IPV4 --port PORT --bots 249 --impaired 25 --with-human --hold-at-capacity --churn 0
~~~

The runner selects its outbound IPv4 interface using its routing table. Add `--bind RUNNER_IPV4` to select an assigned local LAN interface. Each bot connects to its own runner-local loopback relay. The server-facing socket binds separately on the selected LAN address, and accepts replies only from the configured authority address/port. On Linux, allow at least 1,024 open files for the three sockets per bot and process overhead.

After `EGP_SWARM_SATURATED`, the assigned human client on the authority host, with the matching pilot-token environment, connects directly to the authority using `--demo-swarm --demo-join=PORT --demo-connect=AUTHORITY_IPV4 --demo-swarm-report`. A graphical client also supplies `--rendering-method forward_plus --rendering-driver vulkan`; a CPU-only client supplies `--headless --rendering-method dummy --rendering-driver dummy`. Current `--demo-connect` uses `AUTHORITY_IPV4` as both its local bind and destination, so this human-client example requires that address on the client host. This direct LAN route does not use the loopback driver's `humanProxyPort`. `EGP_SWARM_HOLDING` marks acceptance. Stop owned bots with Ctrl+C, or supply `--cancel-file PATH` and create it to drain them.

The copied helper supports `dotnet SignalRecoverySwarm.dll --self-test` without sockets; current CPU validation remains on the build host.
