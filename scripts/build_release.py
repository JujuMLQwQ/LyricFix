#!/usr/bin/env python3
"""构建当前架构的便携版与安装版。

注意：PyInstaller 不是交叉编译器。x64 / x86 / arm64 必须由对应架构的
Python + Tkinter 环境分别构建。
"""

from __future__ import annotations

import argparse
import importlib.util
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lyricfix.version import VERSION  # noqa: E402


def detect_arch() -> str:
    bits = struct.calcsize("P") * 8
    machine = platform.machine().lower()
    if bits == 32:
        return "x86"
    if "arm" in machine or "aarch64" in machine:
        return "arm64"
    return "x64"


def find_iscc() -> Optional[Path]:
    found = shutil.which("ISCC.exe") or shutil.which("iscc")
    if found:
        return Path(found)
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def build_portable(arch: str) -> Tuple[Path, Path]:
    """构建 onefile 单 exe：Python + tkinter + CustomTkinter 全部内置。"""
    if importlib.util.find_spec("PyInstaller") is None:
        raise RuntimeError("未安装 PyInstaller：先执行 python -m pip install pyinstaller")

    dist_root = ROOT / "dist"
    portable_dir = dist_root / f"portable-{arch}"
    work_dir = ROOT / "build" / f"pyinstaller-{arch}"
    # 单 exe 直接产出到便携目录
    if portable_dir.exists():
        shutil.rmtree(portable_dir)
    portable_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--distpath", str(portable_dir),
        "--workpath", str(work_dir),
        str(ROOT / "packaging" / "lyricfix-onefile.spec"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    exe_path = portable_dir / "LyricFix.exe"
    if not exe_path.exists():
        raise RuntimeError(f"onefile 构建失败：未找到 {exe_path}")

    zip_base = dist_root / f"LyricFix-{VERSION}-portable-win-{arch}"
    zip_path = Path(shutil.make_archive(str(zip_base), "zip", root_dir=str(portable_dir)))
    return zip_path, exe_path


def build_installer(arch: str, required: bool) -> Optional[Path]:
    iscc = find_iscc()
    if iscc is None:
        message = "未找到 Inno Setup 6 的 ISCC.exe，安装版构建跳过。"
        if required:
            raise RuntimeError(message)
        print(message)
        return None

    output_dir = ROOT / "dist" / "installer"
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(iscc),
        f"/DArch={arch}",
        f"/DAppVersion={VERSION}",
        str(ROOT / "packaging" / "lyricfix.iss"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    return output_dir / f"LyricFix-{VERSION}-setup-win-{arch}.exe"


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 LyricFix 当前架构安装包")
    parser.add_argument(
        "--arch",
        choices=("auto", "x64", "x86", "arm64", "arm64-compatible"),
        default="auto",
    )
    parser.add_argument("--skip-installer", action="store_true")
    parser.add_argument("--require-installer", action="store_true")
    args = parser.parse_args()

    arch = detect_arch() if args.arch == "auto" else args.arch
    print(f"BUILD_ARCH={arch} VERSION={VERSION} PYTHON={sys.executable}")

    if arch == "arm64-compatible":
        zip_path, exe_path = build_portable("x64")
        compat_zip = ROOT / "dist" / f"LyricFix-{VERSION}-portable-win-arm64-compatible.zip"
        compat_dir = ROOT / "dist" / "portable-arm64-compatible"
        shutil.copy2(zip_path, compat_zip)
        if compat_dir.exists():
            shutil.rmtree(compat_dir)
        shutil.copytree(ROOT / "dist" / "portable-x64", compat_dir)
        print(f"PORTABLE_ZIP={compat_zip}")
        print(f"GUI_EXE={compat_dir / 'LyricFix.exe'}")
        print("NOTE=ARM64 compatible package uses x64 binaries under Windows 11 ARM emulation")
        return 0

    zip_path, exe_path = build_portable(arch)
    print(f"PORTABLE_ZIP={zip_path}")
    print(f"GUI_EXE={exe_path}")

    installer = None
    if not args.skip_installer:
        installer = build_installer(arch, required=args.require_installer)
    if installer:
        print(f"INSTALLER={installer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
