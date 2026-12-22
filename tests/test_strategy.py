"""Offline checks for the decision layer and the sandbox entrypoint."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import strategy  # noqa: E402


def sample_closes():
    closes = {strategy.BENCHMARK: [100.0, 101.0, 102.0, 103.0]}
    for i, symbol in enumerate(strategy.UNIVERSE):
        drift = (i - 10) * 0.01
        closes[symbol] = [100.0, 100.0 * (1 + drift), 100.0 * (1 + 2 * drift),
                          100.0 * (1 + 3 * drift)]
    return closes


class PickLegs(unittest.TestCase):
    def test_long_strongest_short_weakest(self):
        legs = strategy.pick_legs(sample_closes())
        longs = [leg.symbol for leg in legs if leg.side == "buy"]
        shorts = [leg.symbol for leg in legs if leg.side == "sell"]
        self.assertEqual(longs, list(strategy.UNIVERSE[-3:]))
        self.assertEqual(shorts, list(strategy.UNIVERSE[:3]))

    def test_six_legs_dollar_neutral(self):
        legs = strategy.pick_legs(sample_closes())
        self.assertEqual(len(legs), 6)
        self.assertEqual(sum(1 for leg in legs if leg.side == "buy"), 3)
        self.assertAlmostEqual(strategy.leg_notional(100_000.0) * 6, 150_000.0)

    def test_short_history_rejected(self):
        with self.assertRaises(ValueError):
            strategy.pick_legs({strategy.BENCHMARK: [100.0]})


class Stops(unittest.TestCase):
    def test_basket_stop(self):
        self.assertTrue(strategy.should_flatten_basket(-0.010))
        self.assertFalse(strategy.should_flatten_basket(-0.009))

    def test_leg_stop_both_sides(self):
        self.assertTrue(strategy.should_exit_leg("buy", 100.0, 95.0))
        self.assertTrue(strategy.should_exit_leg("sell", 100.0, 105.0))
        self.assertFalse(strategy.should_exit_leg("buy", 100.0, 105.0))
        self.assertFalse(strategy.should_exit_leg("sell", 100.0, 95.0))


class Mppm(unittest.TestCase):
    def test_cash_par_is_zero(self):
        self.assertAlmostEqual(strategy.mppm([0.0, 0.0]), 0.0)

    def test_gain_beats_par_and_ruin_floors(self):
        self.assertGreater(strategy.mppm([0.0, 0.001]), 0.0)
        self.assertEqual(strategy.mppm([-1.0, 0.5]), -100.0)

    def test_steady_beats_lumpy_at_same_total(self):
        self.assertGreater(strategy.mppm([0.005, 0.005]),
                           strategy.mppm([0.0, 0.010]))


class SandboxEntrypoint(unittest.TestCase):
    def test_main_copies_bind_file_to_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            env = dict(os.environ, MAKEFUN_OUTPUT_DIR=str(out),
                       MAKEFUN_BOT_DIR=str(ROOT))
            run = subprocess.run([sys.executable, str(ROOT / "main.py")],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            copied = json.loads((out / "PREDICTED.json").read_text())
            self.assertIn("handle", copied)
            self.assertIn("receipt", copied)


if __name__ == "__main__":
    unittest.main()
