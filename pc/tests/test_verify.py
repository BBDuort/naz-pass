import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call
import xml.etree.ElementTree as ElementTree

import pytest

from scripts import verify


VALID_COUNTS = {"tests": "1", "skipped": "0", "failures": "0", "errors": "0"}
COMMAND_COUNT = 5
GRADLE_CALL_INDEX = 3
FIRST_FAILED_CALL_COUNT = 1
COMMAND_FAILURE_CODE = 7
INHERITED_PYTHON = "incorrect-python"
INHERITED_MARKER = "inherited-environment"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "ROOT", tmp_path)
    report = tmp_path / "android" / verify.LIVE_REPORT
    report.parent.mkdir(parents=True)
    ElementTree.ElementTree(ElementTree.Element("testsuite", VALID_COUNTS)).write(report)
    runner = Mock()
    monkeypatch.setattr(verify.subprocess, "run", runner)
    return SimpleNamespace(root=tmp_path, report=report, runner=runner)


@pytest.mark.parametrize("platform", ("nt", "posix"))
def test_happy_path_runs_commands_in_order(workspace, monkeypatch, platform, capsys):
    monkeypatch.setattr(verify, "os", SimpleNamespace(name=platform, environ=os.environ))
    android = workspace.root / "android"
    wrapper = str(android / "gradlew.bat") if platform == "nt" else "./gradlew"
    environment = os.environ.copy()
    environment["NAZPASS_PC_PYTHON"] = str(Path(sys.executable).resolve())

    assert verify.main() == verify.SUCCESS_EXIT_CODE

    assert workspace.runner.call_args_list == [
        call([sys.executable, "scripts/check_comments.py"], cwd=workspace.root, env=None, check=True),
        call([sys.executable, "build_apps.py", "--help"], cwd=workspace.root, env=None, check=True),
        call([sys.executable, "-m", "pytest", "pc/tests"], cwd=workspace.root, env=None, check=True),
        call([wrapper, "testDebugUnitTest"], cwd=android, env=environment, check=True),
        call(["git", "diff", "--check"], cwd=workspace.root, env=None, check=True),
    ]
    output = capsys.readouterr().out
    assert "LiveVaultRoundTripTest verified:" in output
    assert "Verification passed." in output


def test_gradle_receives_resolved_python_without_changing_parent_environment(workspace, monkeypatch):
    monkeypatch.setenv("NAZPASS_PC_PYTHON", INHERITED_PYTHON)
    monkeypatch.setenv("NAZPASS_VERIFY_TEST_MARKER", INHERITED_MARKER)

    assert verify.main() == verify.SUCCESS_EXIT_CODE

    environment = workspace.runner.call_args_list[GRADLE_CALL_INDEX].kwargs["env"]
    assert environment["NAZPASS_PC_PYTHON"] == str(Path(sys.executable).resolve())
    assert environment["NAZPASS_VERIFY_TEST_MARKER"] == INHERITED_MARKER
    assert os.environ["NAZPASS_PC_PYTHON"] == INHERITED_PYTHON


@pytest.mark.parametrize("failed_index", range(COMMAND_COUNT))
def test_command_failure_stops_verification(workspace, failed_index, capsys):
    workspace.runner.side_effect = [None] * failed_index + [
        subprocess.CalledProcessError(COMMAND_FAILURE_CODE, "failed-command")
    ]

    assert verify.main() == verify.FAILURE_EXIT_CODE

    assert workspace.runner.call_count == failed_index + FIRST_FAILED_CALL_COUNT
    assert "Verification failed:" in capsys.readouterr().err


@pytest.mark.parametrize("error", (FileNotFoundError("missing-command"), PermissionError("permission-denied")))
def test_unavailable_command_stops_verification(workspace, error):
    workspace.runner.side_effect = error

    assert verify.main() == verify.FAILURE_EXIT_CODE

    assert workspace.runner.call_count == FIRST_FAILED_CALL_COUNT


@pytest.mark.parametrize("invalid_report", (
    None,
    "<testsuite",
    '<testsuites tests="1" skipped="0" failures="0" errors="0"/>',
    {**VALID_COUNTS, "tests": "0"},
    {**VALID_COUNTS, "tests": "-1"},
    {**VALID_COUNTS, "skipped": "1"},
    {**VALID_COUNTS, "failures": "1"},
    {**VALID_COUNTS, "errors": "1"},
    {**VALID_COUNTS, "skipped": "-1"},
    {**VALID_COUNTS, "tests": "invalid"},
    {**VALID_COUNTS, "errors": "0.5"},
    {name: value for name, value in VALID_COUNTS.items() if name != "skipped"},
))
def test_invalid_live_report_fails_before_git_check(workspace, invalid_report, capsys):
    if invalid_report is None:
        workspace.report.unlink()
    elif isinstance(invalid_report, str):
        workspace.report.write_text(invalid_report, encoding="utf-8")
    else:
        ElementTree.ElementTree(ElementTree.Element("testsuite", invalid_report)).write(workspace.report)

    assert verify.main() == verify.FAILURE_EXIT_CODE

    assert workspace.runner.call_count == GRADLE_CALL_INDEX + FIRST_FAILED_CALL_COUNT
    output = capsys.readouterr()
    assert "Verification failed:" in output.err
    assert "Verification passed." not in output.out
