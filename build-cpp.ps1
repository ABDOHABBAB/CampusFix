param([string]$Zig, [switch]$Fetch, [switch]$Demo)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$dependencies = '.course/cpp-deps'
$sqlite = Join-Path $dependencies 'sqlite-amalgamation-3500400'
$localZig = '.course/toolchain/ziglang/zig.exe'
$downloadedZig = '.course/toolchain/zig-x86_64-windows-0.14.1/zig.exe'
if (-not $Zig) {
    $Zig = if (Test-Path $localZig) { $localZig } elseif (Test-Path $downloadedZig) { $downloadedZig } else { 'zig' }
}
function Save-Dependency([string]$Uri, [string]$Destination) {
    if (-not (Test-Path -LiteralPath $Destination)) {
        Write-Host "Downloading $Uri"
        Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $Destination
    }
}
if ($Fetch) {
    New-Item -ItemType Directory -Path $dependencies,'.course/toolchain' -Force | Out-Null
    if (-not (Get-Command $Zig -ErrorAction SilentlyContinue)) {
        $archive = '.course/toolchain/zig.zip'
        Save-Dependency 'https://ziglang.org/download/0.14.1/zig-x86_64-windows-0.14.1.zip' $archive
        Expand-Archive -LiteralPath $archive -DestinationPath '.course/toolchain' -Force
        $Zig = $downloadedZig
    }
    Save-Dependency 'https://raw.githubusercontent.com/yhirose/cpp-httplib/v0.18.3/httplib.h' "$dependencies/httplib.h"
    Save-Dependency 'https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp' "$dependencies/json.hpp"
    $stb = 'https://raw.githubusercontent.com/nothings/stb/f58f558c120e9b32c217290b80bad1a0729fbb2c'
    Save-Dependency "$stb/stb_image.h" "$dependencies/stb_image.h"
    Save-Dependency "$stb/stb_image_write.h" "$dependencies/stb_image_write.h"
    if (-not (Test-Path "$sqlite/sqlite3.c")) {
        Save-Dependency 'https://www.sqlite.org/2025/sqlite-amalgamation-3500400.zip' "$dependencies/sqlite.zip"
        Expand-Archive -LiteralPath "$dependencies/sqlite.zip" -DestinationPath $dependencies -Force
    }
}
if (-not (Get-Command $Zig -ErrorAction SilentlyContinue)) { throw 'Zig is unavailable. Run build-cpp.ps1 -Fetch or supply -Zig.' }
foreach ($file in @('httplib.h','json.hpp','stb_image.h','stb_image_write.h','sqlite-amalgamation-3500400/sqlite3.c')) {
    if (-not (Test-Path "$dependencies/$file")) { throw "Missing $file. Run build-cpp.ps1 -Fetch." }
}
New-Item -ItemType Directory -Path build,'.course/zig-cache' -Force | Out-Null
$env:ZIG_GLOBAL_CACHE_DIR = (Resolve-Path '.course/zig-cache').Path
$env:ZIG_LOCAL_CACHE_DIR = $env:ZIG_GLOBAL_CACHE_DIR
# Avoid generating instructions specific to the build machine's CPU.
& $Zig cc -mcpu=baseline -O2 -DSQLITE_OMIT_LOAD_EXTENSION -c "$sqlite/sqlite3.c" -o build/sqlite3.obj
if ($LASTEXITCODE) { throw 'SQLite compilation failed.' }
& $Zig c++ -mcpu=baseline -std=c++20 -O1 "-I$dependencies" "-I$sqlite" cpp/server.cpp build/sqlite3.obj -lws2_32 -lbcrypt -lcrypt32 -o build/campusfix.exe
if ($LASTEXITCODE) { throw 'CampusFix compilation failed.' }
if ($Demo) {
    & build/campusfix.exe --demo
    if ($LASTEXITCODE) { throw 'CampusFix could not start.' }
}
