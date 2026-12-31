import unittest, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worldlab.sim.engine import Rules, Simulation
from worldlab.sim.terrain import make_island
from worldlab.story.facts import words, year_words


class Sim(unittest.TestCase):
    @classmethod
    def setUpClass(c): c.w = make_island(1); c.a = Simulation(Rules(seed=1, years=260), c.w).run()

    def test_deterministic(s):
        b = Simulation(Rules(seed=1, years=260), s.w).run(); s.assertEqual(s.a.stats, b.stats); s.assertEqual(s.a.events, b.events)

    def test_seed_changes_history(s): s.assertNotEqual([x["pop"] for x in s.a.stats], [x["pop"] for x in Simulation(Rules(seed=2, years=260)).run().stats])
    def test_population_matches_agents(s): s.assertEqual(s.a.stats[-1]["pop"], len(s.a.age)); s.assertEqual(len(s.a.gene), len(s.a.age))
    def test_forest_bounds(s): s.assertTrue((s.a.F >= 0).all() and (s.a.F <= s.a.K + 1e-6).all())
    def test_everyone_lives_somewhere_alive(s): s.assertTrue(all(s.a.sett[i].dead is None for i in np.unique(s.a.home)))
    def test_scarcity_shrinks_population(s): s.assertLess(Simulation(Rules(seed=1, years=260, food_per_person=.1), s.w).run().stats[-1]["pop"], s.a.stats[-1]["pop"])
    def test_no_women_no_future(s):
        x = Simulation(Rules(seed=1, years=120), s.w); x.fem[:] = False; x.run(); s.assertEqual(x.stats[-1]["pop"], 0)
    def test_rivers_run_downhill_to_sea(s): s.assertTrue(s.w.river.any()); s.assertFalse((s.w.river & (s.w.height <= 0)).any())


class Words(unittest.TestCase):
    def test(s): s.assertEqual(year_words(906), "nine oh-six"); s.assertEqual(words(4196), "four thousand one hundred ninety-six"); s.assertEqual(year_words(219), "two nineteen")


if __name__ == "__main__": unittest.main()
