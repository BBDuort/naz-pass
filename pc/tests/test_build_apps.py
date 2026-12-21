import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QApplication

import build_apps
from pc.main import application_icon


CURRENT_VERSION = "4.1.0"
BUILD_FAILURE_CODE = 1
CLI_USAGE_ERROR = 2
ICON_SIZES = (16, 32, 48, 64, 128, 256)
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
        "RELEASE_APK": android / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk",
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
    monkeypatch.setattr(build_apps, "os", SimpleNamespace(name=platform, environ={"NAZPASS_KEY_ALIAS": "fixture"}))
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
    assert command[command.index("--add-data") + 1] == f"{build_apps.DESKTOP_ICON}:assets"
    if platform == "nt":
        assert command[command.index("--icon") + 1] == build_apps.DESKTOP_ICON
    assert run.call_args.kwargs == {"cwd": build_apps.ROOT, "check": True, "env": {}}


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


@pytest.fixture
def signing_inputs(workspace, monkeypatch):
    monkeypatch.chdir(workspace)
    for name in build_apps.SIGNING_VARIABLES:
        monkeypatch.setenv(name, f"fixture-{name}")
    monkeypatch.setenv(build_apps.KEYSTORE_PATH, "notes.txt")
    monkeypatch.setattr(build_apps, "build_pc", Mock())
    monkeypatch.setattr(build_apps.subprocess, "run", Mock())
    return workspace


@pytest.mark.parametrize("args,desktop,task", (
    ([], True, "assembleDebug"),
    (["--pc"], True, None),
    (["--android"], False, "assembleDebug"),
    (["--pc", "--android"], True, "assembleDebug"),
    (["--release"], True, "assembleRelease"),
    (["--android", "--release"], False, "assembleRelease"),
))
def test_cli_targets(signing_inputs, args, desktop, task):
    for apk in (build_apps.DEBUG_APK, build_apps.RELEASE_APK):
        apk.parent.mkdir(parents=True)
        apk.write_text(apk.name)

    build_apps.main(args)

    assert build_apps.build_pc.called == desktop
    run = build_apps.subprocess.run
    if task is None:
        run.assert_not_called()
        return
    run.assert_called_once()
    command, = run.call_args.args
    assert command[1:] == [task]
    environment = run.call_args.kwargs["env"]
    if task == "assembleRelease":
        assert environment[build_apps.KEYSTORE_PATH] == str(signing_inputs / "notes.txt")
        for name in build_apps.SIGNING_VARIABLES[1:]:
            assert environment[name] == os.environ[name]
        expected = build_apps.RELEASE_APK
    else:
        assert set(build_apps.SIGNING_VARIABLES).isdisjoint(environment)
        expected = build_apps.DEBUG_APK
    assert (signing_inputs / f"NazPass-Android-v{CURRENT_VERSION}.apk").read_text() == expected.name


def assert_cli_rejected(args, message, capsys):
    with pytest.raises(SystemExit) as error:
        build_apps.main(args)
    assert error.value.code == CLI_USAGE_ERROR
    output = capsys.readouterr()
    assert message in output.err
    assert "fixture-" not in output.err + output.out
    build_apps.build_pc.assert_not_called()
    build_apps.subprocess.run.assert_not_called()


@pytest.mark.parametrize("name", build_apps.SIGNING_VARIABLES)
@pytest.mark.parametrize("value", (None, "", "  \t"))
def test_release_requires_nonblank_inputs(signing_inputs, monkeypatch, capsys, name, value):
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)
    assert_cli_rejected(["--release"], name, capsys)


@pytest.mark.parametrize("path", ("absent", "."))
def test_release_requires_existing_file(signing_inputs, monkeypatch, capsys, path):
    monkeypatch.setenv(build_apps.KEYSTORE_PATH, path)
    assert_cli_rejected(["--android", "--release"], "existing keystore file", capsys)


def test_pc_only_rejects_release(signing_inputs, capsys):
    assert_cli_rejected(["--pc", "--release"], "--android", capsys)


def test_release_never_copies_debug_apk(signing_inputs):
    build_apps.DEBUG_APK.parent.mkdir(parents=True)
    build_apps.DEBUG_APK.write_bytes(ARTIFACT_CONTENT)
    with pytest.raises(FileNotFoundError):
        build_apps.main(["--android", "--release"])
    assert not (signing_inputs / f"NazPass-Android-v{CURRENT_VERSION}.apk").exists()


_APP = None


def qt_application():
    global _APP
    os.environ.setdefault("QT_QPA_PLATFORM", "minimal")
    _APP = QApplication.instance() or QApplication([])
    return _APP


def test_desktop_icon_from_source_and_bundle(tmp_path, monkeypatch):
    app = qt_application()
    monkeypatch.chdir(tmp_path)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    source = application_icon()
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert application_icon().isNull()
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "nazpass.ico").write_bytes(build_apps.DESKTOP_ICON.read_bytes())
    bundled = application_icon()
    for pixels in ICON_SIZES:
        size = QSize(pixels, pixels)
        for icon in (source, bundled):
            assert size in icon.availableSizes()
            assert icon.pixmap(size).size() == size
    assert app is QApplication.instance()
