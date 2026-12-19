"""Exercise the timer against a simulated backlight, never the real panel."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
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

        self.cover = Mock()
        stub = patch.multiple(d, RUNTIME=folder, DEVICE=folder, SAVED=folder / "saved",
                              black_cover=self.cover, change=write,
                              request=lambda cmd: [{"id":3,"monitor":"eDP-1"}])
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

    def dim(self):
        self.tick(0)
        self.tick(300)
        self.tick(302)

    def blank(self):
        self.dim()
        self.tick(902)
        self.tick(904)

    def test_ten_minutes_after_dimming_then_fade_to_black(self):
        self.dim()
        self.tick(901.99)
        self.tick(902)
        self.assertEqual(self.writes, [5])
        self.tick(903)
        self.assertTrue(0 < d.read_level() < 5)
        self.cover.assert_not_called()
        self.tick(904)
        self.tick(1800)
        self.assertEqual(d.read_level(), 0)
        self.cover.assert_called_once()
        self.tick(1801, x=1920)
        self.cover.return_value.terminate.assert_called_once()
        self.tick(1801.6, x=1920)
        self.assertTrue(0 < d.read_level() < 173)
        self.tick(1803, x=1920)
        self.assertEqual(d.read_level(), 173)
        self.assertFalse(d.SAVED.exists())

    def test_already_low_blanks_and_restores_exact_setting(self):
        for initial in (1, 4, 5):
            self.level.write_text(str(initial))
            self.writes.clear()
            self.tick(0)
            self.tick(300)
            self.tick(899.99)
            self.assertFalse(self.writes)
            self.tick(900)
            self.tick(902)
            self.tick(903, focus=0)
            self.tick(905, focus=0)
            self.assertEqual(self.writes, [0, initial])

    def test_manual_zero_is_never_owned(self):
        self.level.write_text("0")
        for t in range(0, 2000, 300):
            self.tick(t)
        self.tick(2000, focus=0)
        self.assertFalse(self.writes)
        self.cover.assert_not_called()

    def test_blackout_countdown_resets_after_return(self):
        self.dim()
        self.tick(901, events=[(b"focusedmon", b"eDP-1,3")])
        self.tick(903)
        self.tick(1201)
        self.tick(1203)
        self.tick(1802)
        self.assertEqual(self.writes, [5, 173, 5])
        self.cover.assert_not_called()

    def test_disconnect_while_black(self):
        self.blank()
        self.screens.remove(self.ext)
        self.tick(905)
        self.tick(907)
        self.assertEqual(self.writes, [5, 0, 173])
        self.cover.return_value.terminate.assert_called_once()

    def test_manual_override_while_black(self):
        self.blank()
        self.level.write_text("37")
        self.tick(905)
        self.tick(907, focus=0)
        self.assertEqual(d.read_level(), 37)
        self.assertFalse(d.SAVED.exists())
        self.cover.return_value.terminate.assert_called_once()

    def test_cleanup_after_blackout(self):
        self.blank()
        self.simulate_stop()
        self.assertEqual(d.read_level(), 173)

    def test_gradual_both_ways(self):
        self.tick(0)
        self.tick(300)
        self.assertFalse(self.writes)
        for frame in range(1, 61):
            self.tick(300 + frame / 30)
        down = self.writes.copy()
        self.assertGreater(len(down), 40)
        self.assertEqual(down, sorted(set(down), reverse=True))
        self.assertEqual(down[-1], 5)
        self.assertGreater(down[0], 165)
        self.tick(303, focus=0)
        self.assertEqual(self.writes, down)
        for frame in range(1, 37):
            self.tick(303 + frame / 30, focus=0)
        up = self.writes[len(down):]
        self.assertGreater(len(up), 25)
        self.assertEqual(up, sorted(set(up)))
        self.assertLess(up[0], 12)
        self.assertEqual(up[-1], 173)
        self.assertFalse(d.SAVED.exists())

    def test_return_halfway_reverses_from_current_level(self):
        self.tick(0)
        self.tick(300)
        self.tick(301)
        self.assertEqual(self.writes, [89])
        self.tick(301.1, focus=0)
        self.assertEqual(self.writes, [89])
        self.tick(301.7, focus=0)
        self.tick(302.4, focus=0)
        self.assertEqual(self.writes, [89, 131, 173])

    def test_manual_change_during_either_fade(self):
        for restoring in (False, True):
            self.tick(0)
            self.tick(300)
            self.tick(301)
            if restoring:
                self.tick(302)
                self.tick(303, focus=0)
                self.tick(303.6, focus=0)
            before = self.writes.copy()
            self.level.write_text("48")
            self.tick(304, focus=0 if restoring else 1)
            self.tick(306, focus=0)
            self.assertEqual(self.writes, before)
            self.assertEqual(d.read_level(), 48)
            self.assertFalse(d.SAVED.exists())
            self.level.write_text("173")

    def test_cursor_during_drag_restores_exact_level(self):
        self.tick(0)
        self.tick(299.99)
        self.assertFalse(self.writes)
        self.tick(300)
        self.tick(530)
        self.assertEqual(self.writes, [5])
        self.tick(531, x=1920)
        self.tick(533, x=1920)
        self.assertEqual(self.writes, [5, 173])
        self.assertFalse(d.SAVED.exists())

    def test_below_and_at_limit_unchanged_during_first_stage(self):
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
            self.dim()
            self.tick(303, x=1921)
            self.tick(305, x=1921)
            self.assertEqual(self.writes, [5, initial])

    def test_manual_zero_while_dimmed_is_preserved(self):
        self.dim()
        self.level.write_text("0")
        self.tick(303, focus=0)
        self.assertEqual(self.writes, [5])
        self.assertEqual(d.read_level(), 0)
        self.assertFalse(d.SAVED.exists())

    def test_keyboard_move_restarts_countdown(self):
        self.dim()
        self.tick(304, events=[(b"movewindowv2",b"123,3,3")])
        self.tick(603)
        self.assertEqual(self.writes, [5, 173])
        self.tick(604)
        self.tick(606)
        self.assertEqual(self.writes, [5, 173, 5])

    def test_active_laptop_window_or_short_visit(self):
        self.tick(0)
        self.tick(280, focus=0)
        self.tick(300)
        self.tick(580,events=[(b"focusedmon",b"eDP-1,3")])
        self.tick(600)
        self.assertFalse(self.writes)
        self.tick(880)
        self.tick(882)
        self.tick(883, focus=0)
        self.tick(885, focus=0)
        self.assertEqual(self.writes, [5, 173])

    def test_manual_override_wins(self):
        self.dim()
        self.level.write_text("10")
        self.tick(303)
        self.tick(304, x=2020)
        self.assertEqual(self.writes, [5])
        self.assertEqual(d.read_level(),10)

    def test_disconnect(self):
        self.dim()
        self.screens.remove(self.ext)
        self.tick(303)
        self.tick(305)
        self.assertEqual(self.writes, [5, 173])

    def test_mirror_virtual_disabled_off(self):
        for key,value in [('mirrorOf','eDP-1'),('name','HEADLESS-1'),
                          ('dpmsStatus',False),('disabled',True)]:
            self.screens = [dict(self.ext, **{key:value}), self.panel]
            self.tick(0)
            self.tick(300)
            self.assertFalse(self.writes)

    def simulate_stop(self):
        with patch.object(d.time, "monotonic", side_effect=[0, 0.6, 1.2]), \
                patch.object(d.time, "sleep"):
            d.restore()
            d.restore()
        self.assertFalse(d.SAVED.exists())

    def test_cleanup_after_stop(self):
        self.dim()
        self.simulate_stop()
        self.assertEqual(self.writes, [5, 89, 173])

    def test_cleanup_mid_fade(self):
        self.tick(0)
        self.tick(300)
        self.tick(301)
        self.simulate_stop()
        self.assertEqual(self.writes, [89, 131, 173])

    def test_cleanup_preserves_manual_change(self):
        self.dim()
        self.level.write_text("42")
        self.simulate_stop()
        self.assertEqual(self.writes, [5])
        self.assertEqual(d.read_level(), 42)

    def test_legacy_saved_level(self):
        self.level.write_text("5")
        d.SAVED.write_text("173")
        self.simulate_stop()
        self.assertEqual(self.writes, [89, 173])


if __name__ == "__main__":
    unittest.main()
