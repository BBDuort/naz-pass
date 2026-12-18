import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import build_apps


CURRENT_VERSION = "4.0.1"
BUILD_FAILURE_CODE = 1
PRESERVED_CONTENT = b"preserve this file"
ARTIFACT_CONTENT = b"new build"
UNRELATED_FILENAMES = (
    "vault.json",
    "vault-backup.json",
    "notes.txt",
    "OtherApp.exe",
    "NazPass-PC-v4.0.0.exe.bak",
    "NazPass-PC-v4.0.0.txt",
    "NazPass-PC-vacation.exe",
    "NazPass-Android-v4.0.0.apk.bak",
    "NazPass-Android-vacation.apk",
)
DESKTOP_FILENAMES = ("NazPass-PC-v3.1.0.exe", "NazPass-PC-v4.0.0.exe", "NazPass-PC-v4.0.0")
ANDROID_FILENAMES = ("NazPass-Android-v3.1.0.apk", "NazPass-Android-v4.0.0.apk")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    android = tmp_path / "android"
    output = tmp_path / "app"
    output.mkdir()
    for name, value in {
        "ROOT": tmp_path,
        "OUTPUT": output,
        "DESKTOP_BUILD": tmp_path / "build" / "desktop",
        "ANDROID": android,
        "DEBUG_APK": android / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk",
    }.items():
        monkeypatch.setattr(build_apps, name, value)
    for filename in UNRELATED_FILENAMES + DESKTOP_FILENAMES + ANDROID_FILENAMES:
        (output / filename).write_bytes(PRESERVED_CONTENT)
    (output / "NazPass-PC-v2.0.0.exe").mkdir()
    (output / "NazPass-Android-v2.0.0.apk").mkdir()
    return output


def assert_preserved(output, filenames):
    for filename in filenames:
        assert (output / filename).read_bytes() == PRESERVED_CONTENT
    assert (output / "NazPass-PC-v2.0.0.exe").is_dir()
    assert (output / "NazPass-Android-v2.0.0.apk").is_dir()


def create_desktop_work():
    work = build_apps.DESKTOP_BUILD / "NazPass-PC-v3.1.0"
    work.mkdir(parents=True)
    for filename in ("NazPass-PC.spec", "NazPass-PC.pkg", "Analysis.toc"):
        (work / filename).write_bytes(ARTIFACT_CONTENT)


@pytest.mark.parametrize("platform,suffix", (("nt", ".exe"), ("posix", "")))
@pytest.mark.parametrize("keep_other_work", (False, True))
def test_desktop_success_prunes_only_binaries_and_cleans_work(workspace, monkeypatch, platform, suffix, keep_other_work):
    monkeypatch.setattr(build_apps, "os", SimpleNamespace(name=platform))
    create_desktop_work()
    other_work = build_apps.DESKTOP_BUILD.parent / "other-target"
    if keep_other_work:
        other_work.mkdir()
        (other_work / "keep.txt").write_bytes(PRESERVED_CONTENT)
    artifact = workspace / f"NazPass-PC-v{CURRENT_VERSION}{suffix}"
    run = Mock(side_effect=lambda *args, **kwargs: artifact.write_bytes(ARTIFACT_CONTENT))
    monkeypatch.setattr(build_apps.subprocess, "run", run)

    build_apps.build_pc(CURRENT_VERSION)

    assert artifact.read_bytes() == ARTIFACT_CONTENT
    assert all(not (workspace / filename).exists() for filename in DESKTOP_FILENAMES)
    assert_preserved(workspace, UNRELATED_FILENAMES + ANDROID_FILENAMES)
    assert not build_apps.DESKTOP_BUILD.exists()
    assert build_apps.DESKTOP_BUILD.parent.exists() == keep_other_work
    if keep_other_work:
        assert (other_work / "keep.txt").read_bytes() == PRESERVED_CONTENT
    command, = run.call_args.args
    assert "--clean" in command
    assert run.call_args.kwargs == {"cwd": build_apps.ROOT, "check": True}


@pytest.mark.parametrize("failure", (
    subprocess.CalledProcessError(BUILD_FAILURE_CODE, "PyInstaller"),
    KeyboardInterrupt(),
    None,
))
def test_desktop_failure_cleans_work_and_retains_binaries(workspace, monkeypatch, failure):
    create_desktop_work()
    monkeypatch.setattr(build_apps.subprocess, "run", Mock(side_effect=failure))
    expected_error = type(failure) if failure is not None else FileNotFoundError

    with pytest.raises(expected_error):
        build_apps.build_pc(CURRENT_VERSION)

    assert not build_apps.DESKTOP_BUILD.parent.exists()
    assert_preserved(workspace, UNRELATED_FILENAMES + DESKTOP_FILENAMES + ANDROID_FILENAMES)


def test_android_success_prunes_only_apks(workspace, monkeypatch):
    build_apps.DEBUG_APK.parent.mkdir(parents=True)
    build_apps.DEBUG_APK.write_bytes(ARTIFACT_CONTENT)
    monkeypatch.setattr(build_apps.subprocess, "run", Mock())

    build_apps.build_android(CURRENT_VERSION)

    assert (workspace / f"NazPass-Android-v{CURRENT_VERSION}.apk").read_bytes() == ARTIFACT_CONTENT
    assert all(not (workspace / filename).exists() for filename in ANDROID_FILENAMES)
    assert_preserved(workspace, UNRELATED_FILENAMES + DESKTOP_FILENAMES)


@pytest.mark.parametrize("failure", (subprocess.CalledProcessError(BUILD_FAILURE_CODE, "Gradle"), None))
def test_android_failure_retains_binaries(workspace, monkeypatch, failure):
    monkeypatch.setattr(build_apps.subprocess, "run", Mock(side_effect=failure))
    expected_error = type(failure) if failure is not None else FileNotFoundError

    with pytest.raises(expected_error):
        build_apps.build_android(CURRENT_VERSION)

    assert_preserved(workspace, UNRELATED_FILENAMES + DESKTOP_FILENAMES + ANDROID_FILENAMES)
