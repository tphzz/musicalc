import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "build/scripts/use-system-python-macos.sh"
BASH = shutil.which("bash")


class ApplePythonWorkflowTests(unittest.TestCase):
    def test_both_apple_jobs_select_installed_python_before_build_tools(self):
        for name in ("native-macos-platform.yml", "native-ios-platform.yml"):
            with self.subTest(workflow=name):
                text = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
                self.assertNotIn("actions/setup-python@", text)
                steps = re.split(r"(?m)^      - ", text)[1:]
                selections = [i for i, step in enumerate(steps)
                              if "bash build/scripts/use-system-python-macos.sh" in step]
                self.assertEqual(len(selections), 1)
                self.assertLess(selections[0], next(i for i, step in enumerate(steps)
                                                    if "actions/setup-go@" in step))


@unittest.skipUnless(BASH, "requires GNU Bash")
class InstalledPythonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run([BASH, "-c", 'printf "%s" "${BASH_VERSION:-}"'],
                                capture_output=True, text=True, timeout=30)
        if result.returncode or not result.stdout:
            raise unittest.SkipTest("requires working GNU Bash")

    def run_helper(self, details=None, status=0, missing=False, default=False):
        with tempfile.TemporaryDirectory(prefix="musicalc installed python ") as temporary:
            root = Path(temporary)
            executable = root / "python3"
            if not missing:
                executable.write_text(
                    '#!/usr/bin/env bash\n'
                    'if [[ "$1" != -I || "$2" != -c ]]; then exit 8; fi\n'
                    'if [[ -n "${TEST_PYTHON_DETAILS+x}" ]]; then\n'
                    '  printf "%s\\n" "$TEST_PYTHON_DETAILS"\n'
                    '  exit "$TEST_PYTHON_STATUS"\n'
                    'fi\n'
                    'exec "$TEST_PYTHON_EXECUTABLE" "$@"\n',
                    encoding="utf-8", newline="\n",
                )
                executable.chmod(0o755)
            exports = root / "github-path.txt"
            exports.write_text("existing\n", encoding="utf-8")
            env = {**os.environ, "GITHUB_PATH": str(exports),
                   "PATH": str(root) + os.pathsep + os.environ["PATH"],
                   "TEST_PYTHON_EXECUTABLE": sys.executable,
                   "TEST_PYTHON_STATUS": str(status),
                   "RUNNER_TOOL_CACHE": str(root / "unused-cache")}
            if details is not None:
                env["TEST_PYTHON_DETAILS"] = details
            result = subprocess.run(
                [BASH, str(HELPER)] + ([] if default else [executable.as_posix()]),
                env=env, capture_output=True, text=True, timeout=30,
            )
            return result, exports.read_text(encoding="utf-8").splitlines()

    def test_default_selection_uses_an_installed_interpreter(self):
        result, exported = self.run_helper(default=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Using installed Python", result.stdout)
        self.assertEqual(exported[0], "existing")
        self.assertEqual(len(exported), 2)

    def test_real_installed_python_is_probed_and_exported_with_spaces_in_path(self):
        result, exported = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Using installed Python", result.stdout)
        self.assertEqual(exported[0], "existing")
        self.assertEqual(len(exported), 2)
        self.assertIn("musicalc installed python ", exported[1])
        self.assertNotIn("unused-cache", result.stdout + " ".join(exported))

    def test_supported_minor_and_patch_versions_are_accepted(self):
        for details in ("3.10.0 64", "3.13.14 64", "3.14.2 64", "3.15.999 64"):
            with self.subTest(details=details):
                result, exported = self.run_helper(details)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(details, result.stdout)
                self.assertEqual(len(exported), 2)

    def test_old_32_bit_and_malformed_runtimes_fail_without_exporting(self):
        for details in ("3.9.9 64", "2.7.18 64", "3.13.14 32", "", "invalid", "3.13.14 64\nextra"):
            with self.subTest(details=details):
                result, exported = self.run_helper(details)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("64-bit Python 3.10 or newer", result.stderr)
                self.assertEqual(exported, ["existing"])

    def test_missing_or_failed_interpreter_stops_without_exporting(self):
        for options in ({"missing": True}, {"details": "3.13.14 64", "status": 7}):
            with self.subTest(options=options):
                result, exported = self.run_helper(**options)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Python", result.stderr)
                self.assertEqual(exported, ["existing"])


if __name__ == "__main__":
    unittest.main()
