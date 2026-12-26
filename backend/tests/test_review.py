import json
import unittest
from app.review import summarize


def run_review(*starts):
    rows = ({"payload": json.dumps(dict(sequence_start=i, sequence=i+19, samples=[7]*20,
            bpm=0, sqi=0, simulated=True, lead_status="disconnected"))} for i in starts)
    return summarize(rows, len(starts))


class ReviewTests(unittest.TestCase):
    def test_gap(self):
        r = run_review(0, 60)
        self.assertEqual((r["missing"], r["coverage"], r["off"], r["flat"]), (40, 50, 2, 2))
        self.assertEqual(r["means"], {"bpm": None, "rr_ms": None, "sqi": 0})

    def test_overlap(self):
        self.assertIsNone(run_review(10, 10)["coverage"])
        self.assertIsNone(run_review()["coverage"])

    def test_long_session(self):
        r = run_review(*range(0, 20020, 20))
        self.assertLessEqual(len(r["trend"]), 180)
        self.assertEqual(r["coverage"], 100)
        self.assertEqual(r["source"], "Simulation")
