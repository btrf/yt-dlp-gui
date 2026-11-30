# Build the Android APK in a Linux container (Windows host).
#
#   powershell -File android/build-docker.ps1
#   powershell -File android/build-docker.ps1 -Arch x86_64
#
# Requires Docker Desktop. The first run downloads the SDK, the NDK and the
# PySide6 Android wheels (several GB); later runs reuse android/build.
param(
    [ValidateSet("aarch64", "x86_64")]
    [string]$Arch = "aarch64"
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$image = "yt-dlp-gui-android"

Write-Host "==> Building the toolchain image ($image)"
docker build -f (Join-Path $PSScriptRoot "Dockerfile") -t $image $repo
if ($LASTEXITCODE -ne 0) { throw "docker build failed" }

Write-Host "==> Building the APK ($Arch)"
docker run --rm `
    -e "ANDROID_ARCH=$Arch" `
    -v "${repo}:/work" `
    -w /work `
    $image bash android/build.sh
if ($LASTEXITCODE -ne 0) { throw "APK build failed" }
