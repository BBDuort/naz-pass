import argparse
import ast
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


BUILD_DESCRIPTION = "Build the desktop executable and Android debug APK."
ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "app"
DESKTOP_BUILD = ROOT / "build" / "desktop"
ANDROID = ROOT / "android"
DEBUG_APK = ANDROID / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
DESKTOP_VERSION_FILE = ROOT / "pc" / "ui" / "widgets.py"
ANDROID_BUILD_FILE = ANDROID / "app" / "build.gradle.kts"
ANDROID_VERSION_PATTERN = r'versionName\s*=\s*"([^"]+)"'


def build_version():
    desktop_module = ast.parse(DESKTOP_VERSION_FILE.read_text(encoding="utf-8"))
    desktop_version = next(
        ast.literal_eval(node.value)
        for node in desktop_module.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "APP_VERSION" for target in node.targets)
    )
    android_version = re.search(ANDROID_VERSION_PATTERN, ANDROID_BUILD_FILE.read_text(encoding="utf-8"))
    if android_version is None or android_version.group(1) != desktop_version:
        raise ValueError("Desktop and Android app versions must match before packaging.")
    return desktop_version


def build_pc(version):
    DESKTOP_BUILD.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    desktop_name = f"NazPass-PC-v{version}"
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
            "--windowed", "--name", desktop_name, "--paths", "pc", "--distpath", OUTPUT,
            "--specpath", DESKTOP_BUILD, "--workpath", DESKTOP_BUILD, "pc/main.py",
        ],
        cwd=ROOT,
        check=True,
    )
    desktop_artifact = OUTPUT / (f"{desktop_name}.exe" if windows else desktop_name)
    print(f"Desktop executable: {desktop_artifact}")


def build_android(version):
    wrapper = ANDROID / ("gradlew.bat" if os.name == "nt" else "gradlew")
    subprocess.run([wrapper, "assembleDebug"], cwd=ANDROID, check=True)
    android_artifact = OUTPUT / f"NazPass-Android-v{version}.apk"
    shutil.copyfile(DEBUG_APK, android_artifact)
    print(f"Android APK: {android_artifact}")


def main():
    parser = argparse.ArgumentParser(
        description=BUILD_DESCRIPTION,
        epilog="With no flags, build the desktop executable first, then the Android APK.",
    )
    parser.add_argument("--pc", action="store_true", help="Build the desktop executable.")
    parser.add_argument("--android", action="store_true", help="Build the Android debug APK.")
    targets = parser.parse_args()
    build_both = not (targets.pc or targets.android)

    version = build_version()
    OUTPUT.mkdir(exist_ok=True)
    if targets.pc or build_both:
        build_pc(version)
    if targets.android or build_both:
        build_android(version)


if __name__ == "__main__":
    main()
