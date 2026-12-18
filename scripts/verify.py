import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ElementTree


ROOT = Path(__file__).resolve().parent.parent
LIVE_REPORT = Path("app/build/test-results/testDebugUnitTest/TEST-com.nazpass.engine.LiveVaultRoundTripTest.xml")
MINIMUM_LIVE_TESTS = 1
NO_TEST_PROBLEMS = 0
SUCCESS_EXIT_CODE = 0
FAILURE_EXIT_CODE = 1
REPORT_PROBLEM_COUNTS = ("skipped", "failures", "errors")


def run_command(command, directory, environment=None):
    print(f"Running: {' '.join(map(str, command))}", flush=True)
    subprocess.run(command, cwd=directory, env=environment, check=True)


def verify_live_report(report):
    suite = ElementTree.parse(report).getroot()
    counts = {name: int(suite.attrib[name]) for name in ("tests", *REPORT_PROBLEM_COUNTS)}
    if suite.tag != "testsuite" or counts["tests"] < MINIMUM_LIVE_TESTS:
        raise ValueError(f"LiveVaultRoundTripTest report must contain at least {MINIMUM_LIVE_TESTS} test: {report}")
    if any(counts[name] != NO_TEST_PROBLEMS for name in REPORT_PROBLEM_COUNTS):
        raise ValueError(f"LiveVaultRoundTripTest did not pass without skips: {counts}")
    print(f"LiveVaultRoundTripTest verified: {counts}", flush=True)


def verify():
    run_command([sys.executable, "scripts/check_comments.py"], ROOT)
    run_command([sys.executable, "build_apps.py", "--help"], ROOT)
    run_command([sys.executable, "-m", "pytest", "pc/tests"], ROOT)
    android = ROOT / "android"
    environment = os.environ.copy()
    environment["NAZPASS_PC_PYTHON"] = str(Path(sys.executable).resolve())
    wrapper = str(android / "gradlew.bat") if os.name == "nt" else "./gradlew"
    run_command([wrapper, "testDebugUnitTest"], android, environment)
    verify_live_report(android / LIVE_REPORT)
    run_command(["git", "diff", "--check"], ROOT)


def main():
    try:
        verify()
    except (OSError, subprocess.CalledProcessError, ElementTree.ParseError, KeyError, ValueError) as error:
        print(f"Verification failed: {error}", file=sys.stderr, flush=True)
        return FAILURE_EXIT_CODE
    print("Verification passed.", flush=True)
    return SUCCESS_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
