# LyricFix · Lyrics Repair Tool

> [简体中文](README.md) · **English**

<p align="center">
  <img src="assets/logo.png" alt="LyricFix Logo" width="220"/>
</p>

> v0.5.0 · Python 3.9+ · bundled runtime · CLI + GUI · bilingual UI · Windows x64 / x86 / ARM64 build matrix

Purpose-built to fix messy, corrupted, or private-tagged lyrics downloaded from NetEase Cloud Music. LyricFix recursively scans lyric files and converts them into standard LRC for general-purpose players. Preview is the default; write modes are explicit, and original files are backed up before overwrite.

[![License](https://img.shields.io/badge/license-MIT-2F81F7)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB)](https://www.python.org/)
[![Build](https://img.shields.io/badge/build-GitHub%20Actions-2088FF)](.github/workflows/ci.yml)

Changelog: [简体中文](CHANGELOG.md) · [English](CHANGELOG.en.md)

## Features

- **Recursive scan**: `.lrc`, `.yrc`, `.krc`, `.qrc`, `.txt`; extensions are configurable
- **Format detection**: plain LRC, YRC word-timed lines, YRC JSON credits, QRC inline word tags
- **Cleanup scope**: private/source metadata, promo lines, common mojibake, invisible garbage characters, malformed timestamps
- **Time normalization**: `[00:75.00]` becomes `[01:15.00]`; 2- or 3-digit precision
- **Safe writing**: preview first; automatic backup before in-place overwrite; output directories preserve relative structure
- **Auditable**: per-file error isolation, log page, JSON report, per-item statistics
- **Bilingual UI**: Simplified Chinese / English switch at runtime; summary text switches too
- **Detailed preview**: file result list, before/after side-by-side view, and diff view linked by selection
- **About page**: version, Python / platform / architecture, project links, changelog, and license entry
- **Shortcuts**: `Ctrl+P` preview, `Ctrl+Enter` run, `F1` about, with hover tips on key buttons
- **Bundled runtime**: released builds are single-file executables with Python and UI libraries included; works on stripped-down systems
- **Modern UI**: CustomTkinter custom-drawn widgets, dark / light themes, no system white edges
- **Multi-architecture release**: portable and installers for Windows x64 / x86 / ARM64

## Installation

```bash
pip install -e .
```

Or run directly without installation:

```bash
PYTHONPATH=src python -m lyricfix --self-test
```

## Usage

### Preview (default, no writes)

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload"
```

### Overwrite in place (automatic backup)

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload" --inplace
```

### Write to a new directory

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload" --output-dir "H:\Users\Music\LrcFixed"
```

### Graphical interface

```bash
lyricfix --gui
# or
lyricfix-gui
```

The GUI provides path selection, three modes, cleanup options, live progress, result statistics, and change previews.

## Common options

| Option | Description |
| --- | --- |
| `--precision 2\|3` | Timestamp decimal precision |
| `--encoding utf-8\|utf-8-sig\|gb18030` | Output encoding |
| `--line-ending lf\|crlf` | Output line endings |
| `--drop-credits` | Remove lyricist/composer credit lines |
| `--keep-source-meta` | Keep source tags such as `[by:NetEase]` |
| `--exclude DIR` | Exclude a directory; repeatable |
| `--overwrite-output` | Allow overwriting existing files in the output directory |
| `--no-report` | Do not write a JSON report |

## Example

Input:

```text
[by:NetEase Cloud Music]
[k:private]
[16140,3480](16140,480,0)久(16620,420,0)未
[00:75.00]异常时间
```

Output:

```text
[00:16.14]久未
[01:15.00]异常时间
```

## Layout

```text
src/lyricfix/   core library, CLI, GUI, logging, reporting
tests/          unit tests and CLI smoke tests
scripts/        build and portable package scripts
examples/       sample lyrics
.github/workflows/ci.yml
```

## Packaging

PyInstaller is not a cross-compiler: x64 / x86 / ARM64 must be built separately on Windows with matching Python and Tkinter environments.

```bash
python -m pip install pyinstaller
python scripts/build_release.py --arch x64 --require-installer
```

Outputs:

- `dist/LyricFix-<version>-portable-win-<arch>.zip`
- `dist/installer/LyricFix-<version>-setup-win-<arch>.exe`

`build-release.yml` is configured as a three-architecture matrix: x64/x86 use setup-python, ARM64 uses Miniforge + conda-forge, and requires a `windows-11-arm` runner. Installers are built with Inno Setup 6.3+.

Two ARM64 artifacts:

- `portable-win-arm64-compatible.zip`: x64 payload running under Windows 11 ARM emulation
- `portable-win-arm64.zip`: native ARM64 payload built by the GitHub Actions ARM64 runner

Release v0.2.0 includes native x64 / x86 / ARM64 portable builds, an ARM64-compatible build, and installers for all three architectures. The local environment does not have Inno Setup; installers are built by CI and uploaded directly to the Release.

## Self-test

```bash
python -m unittest discover -s tests
python -m lyricfix --self-test
```

## Known limitations

- Encrypted lyric bodies are detected and skipped; the tool does not perform key-based decryption.
- Mojibake repair is enabled only with high confidence; not every mixed-encoding file can be restored.
- Released builds are single-file executables with Python + tkinter + CustomTkinter bundled; stripped-down systems need no runtime installed. Running from source still needs Python 3.9+.
- Native ARM64 packages depend on an ARM64 Windows runner. The local machine verifies x64/x86 only; native ARM64 is built by CI and not imitated locally.
- The repository is published at `JujuMLQwQ/LyricFix`; Release assets and CI artifacts are authoritative on GitHub.

## License

MIT License. See [LICENSE](LICENSE).

**Implementation**: WorkBuddy · **Conventions referenced from**: QiDian Startup Manager (DeepSeek + WorkBuddy)

Project homepage: [JujuMLQwQ](https://github.com/JujuMLQwQ) · jujuawa@qq.com · [Bilibili](https://space.bilibili.com/1756877573)
