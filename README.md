# Windows assistant

A Windows service and Android companions for local voice commands, reminders and homelab monitoring.

- [Operations](docs/README.md#operation) covers the installed gateway, dashboard and health checks. The commands assume a configured Windows host.
- [Routing](gateway/router.py) selects services. [Startup limits](gateway/startup_limit.py) bound automatic restarts.
- [Android](docs/README.md#android) describes the companion apps under [speaker](speaker). Model files, signing keys and device settings belong outside the checkout.

Use the [operator guide](docs/README.md) for voice setup and the [acceptance checklist](docs/Acceptance.md) before changing a deployment. Work from the repository root when running relative commands.

## Test the router

Use the [LabMCP](https://github.com/ShahmLabs/LabMCP) Windows Python environment with its dependencies installed. Set `LABMCP_SOURCE` to the directory containing `awac/` if it differs from the installed location. For sibling source checkouts, run the following from this repository.

~~~powershell
$env:LABMCP_SOURCE = (Resolve-Path ..\LabMCP).Path
cd gateway
python -B -m unittest test_router test_startup_limit
~~~

The service loads credentials and opens its rotating log at startup. The test suite uses fixture credentials and mocked transports.

## Host settings

Copy .env.example to .env at the repository root and enter ASSISTANT_HOST without a scheme or port. PowerShell and the vault connector also accept the process variable. Use ./config/Render-OpenClaw.ps1 to emit the host-specific JSON for your private runtime. Keep the rendered configuration outside Git. The Android builds read ASSISTANT_HOST, RELAY_BIND_IP and RELAY_PEER_IP from the environment or speaker/local.properties. Set ASSISTANT_HOST in Termux for the Galaxy companion.

For AWAC maintenance, set $env:AWAC_RESIDENCY_STAGE to the directory returned by the sibling AWAC-Residency repository's residency/Stage.ps1 before running the commands under awac. Root launchers preserve existing scheduled tasks.

The configuration renderer accepts ASSISTANT_SOURCE for the path used by OpenClaw, ASSISTANT_ROOT for private runtime data, LABMCP_SOURCE for the server checkout, OPENCODE_WORKSPACE for companion tools and UV_EXE for the uv executable. Render from the same checkout path used by the running tasks. Set persistent variables for the scheduled account before registering new tasks.
