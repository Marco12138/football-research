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
from src.threshold_sensitivity import (
    calculate_threshold_sensitivity,
    create_pressure_thresholds,
    summarize_best_thresholds,
)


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

    def test_threshold_grid_is_inclusive(self) -> None:
        """Create the complete 1.5m to 5m threshold sequence."""
        thresholds = create_pressure_thresholds()

        self.assertEqual(len(thresholds), 15)
        self.assertTrue(math.isclose(thresholds[0], 1.5))
        self.assertTrue(math.isclose(thresholds[-1], 5.0))

    def test_threshold_sensitivity_selects_best_f1(self) -> None:
        """Select the threshold with the strongest controlled-sample F1."""
        frame = pd.DataFrame(
            {
                "nearest_defender_distance_m": [1.0, 1.8, 2.8, 4.5],
                "statsbomb_under_pressure": [True, True, False, False],
            }
        )
        sensitivity = calculate_threshold_sensitivity(
            frame,
            thresholds=[1.5, 2.0, 3.0],
        )
        recommendations = summarize_best_thresholds(sensitivity)
        best_f1 = recommendations.loc[
            recommendations["criterion"].eq("f1_score")
        ].iloc[0]

        self.assertTrue(math.isclose(best_f1["best_threshold_m"], 2.0))
        self.assertTrue(math.isclose(best_f1["f1_score"], 1.0))


if __name__ == "__main__":
    unittest.main()
