# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：由当前架构的 Python 构建对应架构 GUI 包。"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"

hidden = [
    "lyricfix",
    "lyricfix.cli",
    "lyricfix.constants",
    "lyricfix.core",
    "lyricfix.gui",
    "lyricfix.i18n",
    "lyricfix.logging_utils",
    "lyricfix.models",
    "lyricfix.version",
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
        (str(ROOT / "README.md"), "."),
        (str(ROOT / "LICENSE"), "."),
        (str(SRC / "lyricfix" / "assets" / "logo.png"), "assets"),
        (str(SRC / "lyricfix" / "assets" / "app.ico"), "assets"),
        (str(SRC / "lyricfix" / "assets" / "changelog.zh.txt"), "assets"),
        (str(SRC / "lyricfix" / "assets" / "changelog.en.txt"), "assets"),
    ],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LyricFix",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ROOT / "assets" / "app.ico"),
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LyricFix",
)
