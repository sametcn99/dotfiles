"""Exercise the timer against a simulated backlight, never the real panel."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import panel_dimmer as d


class TestPanel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.level = folder / "brightness"
        self.level.write_text("173")
        (folder / "max_brightness").write_text("496")
        self.writes = []

        def write(value):
            self.writes.append(value)
            self.level.write_text(str(value))

        stub = patch.multiple(d, RUNTIME=folder, DEVICE=folder, SAVED=folder / "saved",
                              change=write, request=lambda cmd: [{"id":3,"monitor":"eDP-1"}])
        stub.start()
        self.addCleanup(stub.stop)
        self.timer = d.Timer()
        self.ext = dict(name="HDMI-A-1", id=1, x=0, y=0, width=1920, height=1080,
                        scale=1, transform=0, focused=True, disabled=False, dpmsStatus=True)
        self.panel = dict(self.ext, id=0, name="eDP-1", x=1920, width=2880, height=1800,
                          scale=1.6, focused=False)
        self.screens = [self.ext, self.panel]

    def tick(self, t, x=100, focus=1, events=()):
        away = d.external_use(self.screens, {"x":x,"y":123}, {"monitor":focus})
        self.timer.tick(t, away, d.entered_panel(events))

    def test_cursor_during_drag_restores_exact_level(self):
        self.tick(0)
        self.tick(299.99)
        self.assertFalse(self.writes)
        self.tick(300)
        self.tick(530)
        self.assertEqual(self.writes, [5])
        self.tick(531, x=1920)
        self.assertEqual(self.writes, [5, 173])
        self.assertFalse(d.SAVED.exists())

    def test_below_and_at_limit_never_write(self):
        for initial in (0, 1, 4, 5):
            self.level.write_text(str(initial))
            self.tick(0)
            self.tick(300)
            self.tick(605)
            self.tick(700, x=2000)
            self.assertFalse(d.SAVED.exists())
            self.assertFalse(self.writes)

    def test_one_percent_rounding_and_lower_manual_levels(self):
        for maximum, expected in [(496, 5), (255, 3), (100, 1), (15, 1)]:
            (self.level.parent / "max_brightness").write_text(str(maximum))
            self.assertEqual(d.target(), expected)
        (self.level.parent / "max_brightness").write_text("496")
        for initial in (6, 10, 25):
            self.level.write_text(str(initial))
            self.writes.clear()
            self.tick(0)
            self.tick(300)
            self.tick(301, x=1921)
            self.assertEqual(self.writes, [5, initial])

    def test_manual_zero_while_dimmed_is_preserved(self):
        self.tick(0)
        self.tick(300)
        self.level.write_text("0")
        self.tick(301, focus=0)
        self.assertEqual(self.writes, [5])
        self.assertEqual(d.read_level(), 0)
        self.assertFalse(d.SAVED.exists())

    def test_keyboard_move_restarts_countdown(self):
        self.tick(0)
        self.tick(300)
        self.tick(304, events=[(b"movewindowv2",b"123,3,3")])
        self.tick(603)
        self.assertEqual(self.writes, [5, 173])
        self.tick(604)
        self.assertEqual(self.writes, [5, 173, 5])

    def test_active_laptop_window_or_short_visit(self):
        self.tick(0)
        self.tick(280, focus=0)
        self.tick(300)
        self.tick(580,events=[(b"focusedmon",b"eDP-1,3")])
        self.tick(600)
        self.assertFalse(self.writes)
        self.tick(880)
        self.tick(881,focus=0)
        self.assertEqual(self.writes, [5, 173])

    def test_manual_override_wins(self):
        self.tick(0)
        self.tick(300)
        self.level.write_text("10")
        self.tick(303)
        self.tick(304, x=2020)
        self.assertEqual(self.writes, [5])
        self.assertEqual(d.read_level(),10)

    def test_disconnect(self):
        self.tick(0)
        self.tick(300)
        self.screens.remove(self.ext)
        self.tick(303)
        self.assertEqual(self.writes, [5, 173])

    def test_mirror_virtual_disabled_off(self):
        for key,value in [('mirrorOf','eDP-1'),('name','HEADLESS-1'),
                          ('dpmsStatus',False),('disabled',True)]:
            self.screens = [dict(self.ext, **{key:value}), self.panel]
            self.tick(0)
            self.tick(300)
            self.assertFalse(self.writes)

    def test_cleanup_after_stop(self):
        self.tick(0)
        self.tick(300)
        d.update(False)
        d.update(False)
        self.assertEqual(self.writes, [5, 173])


if __name__ == "__main__":
    unittest.main()
