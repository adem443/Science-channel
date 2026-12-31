import sys, unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ci_gate import decide, tag

Q = [{"episode": "a", "cut": "x"}, {"episode": "b", "cut": "x"}]; U = lambda d, h, m=0: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)
class Gate(unittest.TestCase):
    def go(s, *a, **k): return decide(Q, *a, **k)[0]
    def test_before_23_waits(s): s.assertIsNone(s.go({}, [], U(30, 19, 59)))
    def test_23_starts(s): s.assertEqual(s.go({}, [], U(30, 20)), Q[0])
    def test_after_midnight_still_tonight(s): s.assertEqual(s.go({}, [], U(31, 1)), Q[0]); s.assertIsNone(s.go({tag(Q[0]): U(30, 21)}, [], U(31, 1)))
    def test_next_night_next_episode(s): s.assertEqual(s.go({tag(Q[0]): U(30, 21)}, [], U(31, 20)), Q[1])
    def test_two_failures_stop(s): s.assertIsNone(s.go({}, [U(30, 20), U(30, 22)], U(30, 23)))
    def test_empty_queue(s): s.assertIsNone(s.go({tag(q): U(1, 1) for q in Q}, [], U(30, 21)))
    def test_manual_any_time(s): s.assertEqual(s.go({}, [], U(30, 9), manual=True), Q[0])
if __name__ == "__main__": unittest.main()
