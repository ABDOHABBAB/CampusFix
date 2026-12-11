param([string]$Zig, [switch]$Fetch, [switch]$Demo)
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "build-cpp.ps1") -Zig $Zig -Fetch:$Fetch -Demo:$Demo
