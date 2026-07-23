"""Tests for the single-match geometric pressure validation metrics."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.pressure_metrics import summarize_pressure_validation


class PressureValidationTests(unittest.TestCase):
    """Verify the binary agreement calculations on a controlled sample."""

    def test_confusion_metrics_and_outlier_count(self) -> None:
        """Compute expected agreement metrics for a four-pass example."""
        frame = pd.DataFrame(
            {
                "nearest_defender_distance_m": [1.0, 3.0, 5.0, 20.0],
                "distance_pressure_band": ["high", "medium", "low", "low"],
                "statsbomb_under_pressure": [True, False, True, False],
                "geometric_under_pressure": [True, True, False, False],
                "pressure_label_agreement": [True, False, False, True],
                "distance_outlier": [False, False, False, True],
            }
        )

        summary = summarize_pressure_validation(frame).set_index("metric")["value"]

        self.assertEqual(summary["sample_size"], 4)
        self.assertEqual(summary["true_positive"], 1)
        self.assertEqual(summary["false_positive"], 1)
        self.assertEqual(summary["false_negative"], 1)
        self.assertEqual(summary["true_negative"], 1)
        self.assertTrue(math.isclose(summary["agreement_rate"], 0.5))
        self.assertTrue(math.isclose(summary["precision"], 0.5))
        self.assertTrue(math.isclose(summary["recall"], 0.5))
        self.assertEqual(summary["distance_outlier_count"], 1)


if __name__ == "__main__":
    unittest.main()
