$ErrorActionPreference = 'Stop'

$arch = $env:PROCESSOR_ARCHITEW6432
if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
if ($arch -ne 'ARM64') {
    throw "原生 ARM64 构建必须在 ARM64 Windows 上运行；当前架构：$arch"
}

$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

if (-not (Get-Command conda -ErrorAction SilentlyContinue)) {
    throw "未找到 conda。请先安装 Miniforge3 Windows ARM64：https://github.com/conda-forge/miniforge"
}

if (-not (Get-Command ISCC.exe -ErrorAction SilentlyContinue)) {
    Write-Host "正在安装 Inno Setup 6..."
    winget install --id JRSoftware.InnoSetup -e --silent
    $env:Path += ";C:\Program Files (x86)\Inno Setup 6"
}

$envPrefix = Join-Path $repo '.env-arm64'
conda create -p $envPrefix -c conda-forge python=3.14 pyinstaller=6.22.3 tk -y
conda run -p $envPrefix python -m pip install -e .
conda run -p $envPrefix python scripts/build_release.py --arch arm64 --require-installer
