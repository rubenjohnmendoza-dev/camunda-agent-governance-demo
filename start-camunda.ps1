# Starts Camunda 8 Run for this PC only. Ctrl+C or stop-camunda.ps1 stops it.
# Camunda's local default has no password on its API, so nothing may listen on the network.
$env:SERVER_ADDRESS = '127.0.0.1'
$env:MANAGEMENT_SERVER_ADDRESS = '127.0.0.1'
$env:ZEEBE_GATEWAY_NETWORK_HOST = '127.0.0.1'
$env:CAMUNDA_API_GRPC_ADDRESS = '127.0.0.1'
# Java opens small socket files in the temp folder, and Windows refuses that in some places. This folder works.
$sockets = "$PSScriptRoot\runtime\tmp"
New-Item -ItemType Directory -Force $sockets | Out-Null
$env:JAVA_TOOL_OPTIONS = "`"-Djdk.net.unixdomain.tmpdir=$sockets`""
Set-Location "$PSScriptRoot\runtime\c8run-8.10.16"
.\c8run.exe start --disable-connectors --no-browser
