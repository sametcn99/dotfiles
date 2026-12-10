#!/usr/bin/env python3
"""Test ordering and failures without touching audio, displays, or playback."""
import importlib.util
from pathlib import Path
import subprocess
import json
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quiet", ROOT / "lock-screen-quiet.py")
quiet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quiet)


class QuietTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name) / "omarchy-lock-audio.json"
        environment = patch.dict(quiet.os.environ, XDG_RUNTIME_DIR=temporary.name)
        environment.start()
        self.addCleanup(environment.stop)

    def test_fallback_outputs_muted_before_shutdown_and_players_paused(self):
        calls = []
        def fake(*args):
            calls.append(args)
            if args == ("pactl", "list", "short", "sinks"):
                return "61\thdmi\n62\tspeaker\n"
            if args[-1] == "list":
                return "org.mpris.MediaPlayer2.browser 123\norg.mpris.MediaPlayer2.music 456\norg.other 789\n"
            return ""
        with patch.object(quiet, "run", side_effect=fake):
            quiet.main()
        off = calls.index(("omarchy-brightness-display", "off"))
        for output in ("@DEFAULT_SINK@", "61", "62"):
            command = ("pactl", "set-sink-mute", output, "1")
            self.assertIn(command, calls[:off])
            self.assertIn(command, calls[off + 1:])
        pauses = [c for c in calls if c[-1] == "Pause"]
        self.assertEqual(len(pauses), 2)
        self.assertTrue(all("PlayPause" not in c and "Play" not in c for c in calls))

    def test_missing_services_do_not_block_display_shutdown(self):
        with patch.object(quiet, "run", return_value="") as run:
            quiet.main()
        run.assert_any_call("omarchy-brightness-display", "off")

    def test_timeout_and_missing_commands_are_bounded(self):
        for error in (FileNotFoundError("missing"), subprocess.TimeoutExpired("pactl", 2)):
            with patch.object(quiet.subprocess, "run", side_effect=error), patch("sys.stderr"):
                self.assertIsNone(quiet.run("pactl", "list"))

    def test_failed_player_does_not_prevent_other_players_or_final_mute(self):
        def fake(args, **kwargs):
            self.assertEqual(kwargs["timeout"], 2)
            if args[-1] == "list":
                return subprocess.CompletedProcess(args, 0, "org.mpris.MediaPlayer2.a\norg.mpris.MediaPlayer2.b\n", "")
            if args[-1] == "Pause":
                raise subprocess.TimeoutExpired(args, 2)
            return subprocess.CompletedProcess(args, 0, "", "")
        with patch.object(quiet.subprocess, "run", side_effect=fake) as run, patch("sys.stderr"):
            quiet.main()
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(len([c for c in commands if c[-1] == "Pause"]), 2)
        self.assertEqual(commands[-1], ("pactl", "list", "short", "sinks"))

    def test_repeated_blank_preserves_original_mute_flags(self):
        with patch.object(quiet, "sinks", return_value=[{"name": "hdmi", "mute": False}, {"name": "speaker", "mute": True}]):
            quiet.save_outputs(self.state)
        with patch.object(quiet, "sinks", return_value=[{"name": "hdmi", "mute": True}]):
            quiet.save_outputs(self.state)
        self.assertEqual(json.loads(self.state.read_text()), {"hdmi": False, "speaker": True})

    def test_wake_restores_by_name_after_hdmi_returns_without_resuming(self):
        quiet.write_state(self.state, {"hdmi": False, "speaker": True})
        with patch.object(quiet, "sinks", side_effect=[[{"name": "speaker", "index": 62}], [{"name": "hdmi", "index": 99}]]), patch.object(quiet, "run", return_value="") as run, patch.object(quiet.time, "sleep"):
            quiet.main("wake")
        self.assertEqual([c.args for c in run.call_args_list], [
            ("omarchy-system-wake",),
            ("pactl", "set-sink-mute", "speaker", "1"),
            ("pactl", "set-sink-mute", "hdmi", "0")])
        self.assertFalse(self.state.exists())

    def test_wake_without_saved_state_leaves_audio_untouched(self):
        with patch.object(quiet, "run", return_value="") as run:
            quiet.main("wake")
        run.assert_called_once_with("omarchy-system-wake")

    def test_failed_restore_retains_original_state_for_retry(self):
        quiet.write_state(self.state, {"hdmi": False})
        with patch.object(quiet, "sinks", return_value=[{"name": "hdmi"}]), patch.object(quiet, "run", return_value=None), patch.object(quiet.time, "sleep"):
            quiet.restore_outputs(self.state)
        self.assertEqual(quiet.read_state(self.state), {"hdmi": False})


if __name__ == "__main__":
    unittest.main()
