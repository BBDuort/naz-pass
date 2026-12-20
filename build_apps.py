import argparse
import ast
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


BUILD_DESCRIPTION = "Build the desktop executable and Android APK (debug by default)."
ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "app"
DESKTOP_BUILD = ROOT / "build" / "desktop"
ANDROID = ROOT / "android"
APK_OUTPUT = ANDROID / "app" / "build" / "outputs" / "apk"
DEBUG_APK = APK_OUTPUT / "debug" / "app-debug.apk"
RELEASE_APK = APK_OUTPUT / "release" / "app-release.apk"
KEYSTORE_PATH = "NAZPASS_KEYSTORE_PATH"
SIGNING_VARIABLES = (KEYSTORE_PATH, "NAZPASS_KEYSTORE_PASSWORD", "NAZPASS_KEY_ALIAS", "NAZPASS_KEY_PASSWORD")
DESKTOP_ICON = ROOT / "pc" / "assets" / "nazpass.ico"
DESKTOP_VERSION_FILE = ROOT / "pc" / "ui" / "widgets.py"
ANDROID_BUILD_FILE = ANDROID / "app" / "build.gradle.kts"
ANDROID_VERSION_PATTERN = r'versionName\s*=\s*"([^"]+)"'
VERSION_CAPTURE_GROUP = 1
DESKTOP_ARTIFACT_PATTERN = re.compile(r"NazPass-PC-v[0-9]+(?:\.[0-9]+)*(?:\.exe)?")
ANDROID_ARTIFACT_PATTERN = re.compile(r"NazPass-Android-v[0-9]+(?:\.[0-9]+)*\.apk")


def build_version():
    desktop_module = ast.parse(DESKTOP_VERSION_FILE.read_text(encoding="utf-8"))
    desktop_version = next(
        ast.literal_eval(node.value)
        for node in desktop_module.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "APP_VERSION" for target in node.targets)
    )
    android_version = re.search(ANDROID_VERSION_PATTERN, ANDROID_BUILD_FILE.read_text(encoding="utf-8"))
    if android_version is None or android_version.group(VERSION_CAPTURE_GROUP) != desktop_version:
        raise ValueError("Desktop and Android app versions must match before packaging.")
    return desktop_version


def prune_artifacts(current_artifact, pattern):
    if not current_artifact.is_file():
        raise FileNotFoundError(f"Build did not produce {current_artifact}")
    for candidate in OUTPUT.iterdir():
        if (
            candidate != current_artifact
            and pattern.fullmatch(candidate.name)
            and not candidate.is_symlink()
            and candidate.is_file()
        ):
            candidate.unlink()


def unsigned_environment():
    return {key: value for key, value in os.environ.items() if key not in SIGNING_VARIABLES}


def build_pc(version):
    windows = os.name == "nt"
    desktop_name = f"NazPass-PC-v{version}"
    try:
        DESKTOP_BUILD.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
                "--windowed", "--name", desktop_name, "--paths", "pc", "--distpath", OUTPUT,
                *(["--icon", DESKTOP_ICON] if windows else []),
                "--add-data", f"{DESKTOP_ICON}:assets",
                "--specpath", DESKTOP_BUILD, "--workpath", DESKTOP_BUILD, "pc/main.py",
            ],
            cwd=ROOT,
            check=True,
            env=unsigned_environment(),
        )
    finally:
        if DESKTOP_BUILD.exists():
            shutil.rmtree(DESKTOP_BUILD)
        build_root = DESKTOP_BUILD.parent
        if build_root.is_dir() and not any(build_root.iterdir()):
            build_root.rmdir()
    desktop_artifact = OUTPUT / (f"{desktop_name}.exe" if windows else desktop_name)
    prune_artifacts(desktop_artifact, DESKTOP_ARTIFACT_PATTERN)
    print(f"Desktop executable: {desktop_artifact}")


def release_environment():
    environment = os.environ.copy()
    missing = [name for name in SIGNING_VARIABLES if not environment.get(name, "").strip()]
    if missing:
        raise ValueError("Set nonblank Android signing variables for --release: " + ", ".join(missing))
    keystore = Path(environment[KEYSTORE_PATH])
    if not keystore.is_file():
        raise ValueError(f"Set {KEYSTORE_PATH} to an existing keystore file for --release.")
    environment[KEYSTORE_PATH] = str(keystore.absolute())
    return environment


def build_android(version, signing_environment=None):
    wrapper = ANDROID / ("gradlew.bat" if os.name == "nt" else "gradlew")
    release = signing_environment is not None
    task = "assembleRelease" if release else "assembleDebug"
    environment = signing_environment if release else unsigned_environment()
    subprocess.run([wrapper, task], cwd=ANDROID, check=True, env=environment)
    android_artifact = OUTPUT / f"NazPass-Android-v{version}.apk"
    shutil.copyfile(RELEASE_APK if release else DEBUG_APK, android_artifact)
    prune_artifacts(android_artifact, ANDROID_ARTIFACT_PATTERN)
    print(f"Android APK: {android_artifact}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=BUILD_DESCRIPTION,
        epilog="With no flags, build the desktop executable first, then the Android APK.",
    )
    parser.add_argument("--pc", action="store_true", help="Build the desktop executable.")
    parser.add_argument("--android", action="store_true", help="Build the Android APK.")
    parser.add_argument("--release", action="store_true", help="Sign the Android release APK using environment variables.")
    targets = parser.parse_args(argv)
    build_both = not (targets.pc or targets.android)
    if targets.release and targets.pc and not targets.android:
        parser.error("--release requires an Android build. Add --android or omit --pc.")
    try:
        signing_environment = release_environment() if targets.release else None
    except ValueError as error:
        parser.error(str(error))

    version = build_version()
    OUTPUT.mkdir(exist_ok=True)
    if targets.pc or build_both:
        build_pc(version)
    if targets.android or build_both:
        build_android(version, signing_environment)


if __name__ == "__main__":
    main()
