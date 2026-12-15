"""Projector remote: cursor movement, edge scrolling and the OK button (tap / hold)."""
import time
import unittest
from unittest import mock

from helpers import load

cec = load("cec_remote", "remote/cec-remote.py")


class Remote(unittest.TestCase):
    def setUp(self):
        self.calls = []  # commands run: wlrctl's without the binary path

        def run(*cmd):
            self.calls.append(cmd[1:] if cmd[0] == cec.WLRCTL else cmd)

        for name, fake in (("run", run), ("log", lambda msg: None)):
            patcher = mock.patch.object(cec, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        cec.edge.update(since=0.0, last=0.0, acc=[0.0, 0.0])

    def scrolls(self):
        return [c for c in self.calls if c[:2] == ("pointer", "scroll")]


class Cursor(Remote):
    def test_moves_inside_the_screen(self):
        cec.pos = [100, 100]
        cec.step(10, -5)
        self.assertEqual(self.calls, [("pointer", "move", "10", "-5")])
        self.assertEqual(cec.pos, [110, 95])

    def test_past_the_edge_scrolls_a_little(self):
        cec.pos = [500, cec.SCREEN_H - 1]
        cec.step(0, 30)
        self.assertIn(("pointer", "move", "0", "30"), self.calls)  # full move: resyncs at the edge
        self.assertEqual(self.scrolls(), [("pointer", "scroll", "1", "0")])  # one gentle notch
        self.assertEqual(cec.pos, [500, cec.SCREEN_H - 1])

    def test_unknown_position_recenters_first(self):
        cec.pos = None
        cec.step(6, 0)
        self.assertEqual(self.calls[0], ("pointer", "move", "-5000", "-5000"))
        self.assertEqual(cec.pos, [cec.SCREEN_W // 2 + 6, cec.SCREEN_H // 2])

    def test_held_at_the_edge_ramps_up_gently(self):
        cec.pos = [500, cec.SCREEN_H - 1]
        clock = [1000.0]
        per_step = []
        with mock.patch.object(cec.time, "monotonic", lambda: clock[0]):
            for _ in range(90):  # 3 s at 30 steps/s
                before = len(self.scrolls())
                cec.step(0, 40)
                per_step.append(sum(int(c[2]) for c in self.scrolls()[before:]))
                clock[0] += 1 / 30
        # ~12 units/s at first, +10/s each second: about 81 in 3 s, never a jump
        self.assertTrue(60 <= sum(per_step) <= 100, sum(per_step))
        self.assertLessEqual(max(per_step), 2)
        self.assertLessEqual(sum(per_step[:30]), 20)  # the first second is slow
        self.assertGreater(sum(per_step[60:]), sum(per_step[:30]))  # and it speeds up


class OkButton(Remote):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(cec, "OK_HOLD", 0.1)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ok = cec.Ok()

    def press(self, hold, home):
        with mock.patch.object(cec, "at_home", return_value=home):
            self.ok.pressed()
            time.sleep(hold)
            self.ok.released()

    def test_tap_clicks(self):
        self.press(0, home=False)
        self.assertEqual(self.calls, [("pointer", "click", "left")])

    def test_tap_on_home_screen_opens_the_tile(self):
        self.press(0, home=True)
        self.assertEqual(self.calls, [("wtype", "-k", "Return")])

    def test_hold_reloads_without_clicking(self):
        self.press(0.3, home=False)
        self.assertEqual(self.calls, [("wtype", "-k", "F5")])


class Back(Remote):
    def test_goes_home(self):
        cec.go_home()
        self.assertEqual(self.calls, [("wtype", "-M", "alt", "-k", "Home", "-m", "alt")])


if __name__ == "__main__":
    unittest.main()
