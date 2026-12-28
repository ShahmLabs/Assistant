# Windows assistant

A Windows service and Android companions for local voice commands, reminders and homelab monitoring.

- [Operations](assistant/README.md#operation) covers the installed gateway, dashboard and health checks. The commands assume a configured Windows host.
- [Routing](assistant/router.py) selects services. [Startup limits](assistant/startup_limit.py) bound automatic restarts.
- [Android](assistant/README.md#android) describes the companion apps under [speaker](assistant/speaker). Model files, signing keys and device settings belong outside the checkout.

Use the [operator guide](assistant/README.md) for voice setup and the [acceptance checklist](assistant/Acceptance.md) before changing a deployment. Work from the assistant directory when running relative commands.

## Test the router

Use the [LabMCP](https://github.com/ShahmLabs/LabMCP) Windows Python environment with its dependencies installed. Set `LABMCP_SOURCE` to the directory containing `awac.py` if it differs from the installed location. For sibling source checkouts, run the following from this repository.

~~~powershell
$env:LABMCP_SOURCE = (Resolve-Path ..\LabMCP\server).Path
cd assistant
python -B -m unittest test_router test_startup_limit
~~~

The service loads credentials and opens its rotating log at startup. The test suite uses fixture credentials and mocked transports.
