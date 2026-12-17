#!/usr/bin/env python3
"""Test ordering and failures without touching audio, displays, or playback."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quiet", ROOT / "lock-screen-quiet.py")
quiet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quiet)


class QuietTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environment = patch.dict(quiet.os.environ, XDG_RUNTIME_DIR=temporary.name)
        environment.start()
        self.addCleanup(environment.stop)

    def test_blank_and_wake_only_control_backlights_and_displays(self):
        with patch.object(quiet, "run") as run:
            quiet.main()
            quiet.main("blank")
            quiet.main("wake")
        blank = [call("omarchy-brightness-keyboard", "off"),
                 call("omarchy-brightness-display", "off")]
        self.assertEqual(run.call_args_list, blank * 2 + [call("omarchy-system-wake")])

    def test_keyboard_failure_does_not_block_display_shutdown(self):
        errors = [FileNotFoundError("missing"), subprocess.TimeoutExpired("keyboard", 2)]
        for error in errors:
            with self.subTest(error=error), patch("sys.stderr"), patch.object(
                quiet.subprocess, "run", side_effect=[error, subprocess.CompletedProcess([], 0)]
            ) as run:
                quiet.main()
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args.args[0], ("omarchy-brightness-display", "off"))
                self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_invalid_mode_runs_no_commands(self):
        with patch.object(quiet, "run") as run, self.assertRaises(ValueError):
            quiet.main("invalid")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
