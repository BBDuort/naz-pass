import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


BUILD_DESCRIPTION = "Build the desktop executable and Android debug APK."
ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "apps"
DESKTOP_BUILD = ROOT / "build" / "desktop"
ANDROID = ROOT / "android"
DEBUG_APK = ANDROID / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
DESKTOP_NAME = "NazPass-PC"
ANDROID_NAME = "NazPass-Android.apk"


def build_pc():
    DESKTOP_BUILD.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
            "--windowed", "--name", DESKTOP_NAME, "--paths", "pc", "--distpath", OUTPUT,
            "--specpath", DESKTOP_BUILD, "--workpath", DESKTOP_BUILD, "pc/main.py",
        ],
        cwd=ROOT,
        check=True,
    )
    desktop_artifact = OUTPUT / (f"{DESKTOP_NAME}.exe" if windows else DESKTOP_NAME)
    print(f"Desktop executable: {desktop_artifact}")


def build_android():
    wrapper = ANDROID / ("gradlew.bat" if os.name == "nt" else "gradlew")
    subprocess.run([wrapper, "assembleDebug"], cwd=ANDROID, check=True)
    android_artifact = OUTPUT / ANDROID_NAME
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

    OUTPUT.mkdir(exist_ok=True)
    if targets.pc or build_both:
        build_pc()
    if targets.android or build_both:
        build_android()


if __name__ == "__main__":
    main()
