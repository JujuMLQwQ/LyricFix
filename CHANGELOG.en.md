# Changelog

> [简体中文](CHANGELOG.md) · **English**

Version history for LyricFix. It is purpose-built to fix messy, corrupted, or private-tagged lyrics downloaded from NetEase Cloud Music, converting them into standard LRC.

---

## v0.5.0

- Full GUI rebuild with CustomTkinter widgets, eliminating system white edges with unified dark / light palettes.
- Single-file exe (onefile): Python, tkinter and CustomTkinter are all bundled; works on stripped-down Windows with no runtime installed, just double-click.
- Unified across all architectures: x64 / x86 via setup-python, ARM64 via Miniforge, all sharing the same CustomTkinter UI.
- Tabs, cards, combo boxes and the result list are all custom-drawn; before / after / diff preview and file-list linkage are preserved.
- GitHub Release notes are now bilingual (Chinese / English).
- Bumped version to 0.5.0; bilingual README, bilingual changelog and in-app changelog are synchronized.

## v0.4.0

- Rebuilt the GUI as a unified borderless window: custom title bar, custom tabs and custom window controls, removing the white edges caused by the system title bar.
- The title bar now hosts the logo, title, theme switch, language switch and minimize / maximize / close buttons, with drag, double-click maximize and bottom-right resize.
- Dark / light theming now covers the title bar, tabs, progress bar and status bar with one consistent palette; fixed comboboxes falling back to white in dark mode.
- Installer visuals match the app: themed wizard images and colors (Inno Setup `WizardStyle=modern`).
- Bumped version to 0.4.0; bilingual README, bilingual changelog and in-app changelog are synchronized.

## v0.3.0

- Fully refactored the GUI: modern card layout, dark / light themes, consistent typography and spacing.
- Reordered tabs into Run Setup / Changes / Results / Log / About / Changelog.
- Fixed state loss after language or theme switching; file results and preview content are preserved.
- Improved status colors, button hierarchy, and tree readability.
- Bumped version to 0.3.0; bilingual README, bilingual changelog, and in-app changelog are synchronized.

## v0.2.0

- Added Simplified Chinese / English runtime switching in the GUI; summary text switches with the UI.
- Added a dedicated log page with live logs, refresh, and open-log-file actions.
- Added PyInstaller GUI packaging and Inno Setup installer scripts.
- Added `build_release.py` to build portable zip packages and installer executables for the current architecture.
- Added a GitHub Actions three-architecture release matrix: Windows x64 / x86 / ARM64.
- Bumped version to 0.2.0; README documents the build matrix and known limitations.
- Added an ARM64-compatible portable package (x64 payload under Windows 11 ARM emulation) and a native ARM64 build script.
- Switched the ARM64 CI job to Miniforge + conda-forge to avoid non-ARM64 PyInstaller wheels.
- Added `README.en.md`; Chinese and English READMEs link to each other.
- Added a themed logo: music note, lyric line, repair sparkle, and waveform; output `assets/logo.png` and `assets/app.ico`, wired into PyInstaller, Inno Setup, and the GUI.
- Added a branded header and About page; the window icon now uses the themed logo.
- Added before/after side-by-side preview and diff view; preview results keep the original and repaired text.
- Added a file result list showing status / format / details; selecting a row updates before/after/diff preview.
- Expanded the About page with environment details and links to project, changelog, releases, and license.
- Added `Ctrl+P` preview, `Ctrl+Enter` run, `F1` about shortcuts, and hover tips on key buttons.
- Status bar now uses distinct colors for ready / working / done / failed.
- GitHub changelog is now bilingual with `CHANGELOG.en.md`; the GUI has an in-app changelog page that follows the UI language.
- Unified product messaging everywhere: LyricFix fixes messy, corrupted, or private-tagged lyrics downloaded from NetEase Cloud Music and converts them into standard LRC.

## v0.1.0

- Refactored the single-file script into an installable package: core library, CLI, GUI, logging, and reporting layers.
- Added recursive scan, preview-only, in-place overwrite, and output-to-new-directory modes.
- Automatic backup before overwrite; output conflicts are skipped by default and can be overridden with `--overwrite-output`.
- Added conversion from plain LRC, YRC word-timed lines, YRC JSON, and QRC inline word tags into standard LRC.
- Removed private/source metadata, promo lines, invisible characters, common mojibake, and malformed timestamps.
- Added per-file statistics, JSON report, logs, and GUI progress display.
- Fixed an issue where `[key:value]` private tags remained after timestamp cleanup.
- Added `unittest` regression tests, CLI smoke tests, and the initial GitHub Actions CI.
