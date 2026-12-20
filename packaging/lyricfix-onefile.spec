# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onefile spec：把 Python 解释器 + tkinter + CustomTkinter 全部打进单个 exe。

精简版 Windows 无需安装 Python / tkinter / 任何依赖，双击 LyricFix.exe 即可运行。
"""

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
    "customtkinter",
    "darkdetect",
    "PIL",
    "tkinter",
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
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
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="LyricFix",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ROOT / "assets" / "app.ico"),
    disable_windowed_traceback=False,
)
