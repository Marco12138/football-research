"""Gate StatsBomb role imputation against the existing next-touch evaluation."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402
from football_analytics.config import ImputationConfig  # noqa: E402
from football_analytics.interaction_field import (  # noqa: E402
    build_evaluation_result,
    load_library,
)
from football_analytics.interaction_field.role_imputer import (  # noqa: E402
    write_role_imputer,
)


def run_downstream_gate() -> dict:
    """Compare fixed StatsBomb independent events with and without imputation."""
    role_path = analysis_service.storage.role_imputer_path()
    if not role_path.exists():
        raise FileNotFoundError("Run scripts/evaluate_imputation.py first.")
    role_model = json.loads(role_path.read_text(encoding="utf-8"))
    library, library_warnings = load_library(
        analysis_service.storage.calibration_library_path()
    )
    revisions = [
        row
        for row in analysis_service._latest_evaluation_revisions(  # noqa: SLF001
            "independent_evaluation"
        )
        if "events" in row[0].inputs_json
    ]
    baseline_rows = []
    candidate_rows = []
    source_revisions = []
    for record, revision, result, cards in revisions:
        baseline_rows.append(
            analysis_service._evaluate_revision(  # noqa: SLF001
                record,
                revision,
                result,
                cards,
                library,
                library_warnings,
            )
        )
        candidate_rows.append(
            analysis_service._evaluate_revision(  # noqa: SLF001
                record,
                revision,
                result,
                cards,
                library,
                library_warnings,
                impute_missing=True,
                role_imputer=role_model,
            )
        )
        source_revisions.append(
            {
                "analysis_id": record.analysis_id,
                "revision": revision,
                "match_id": (result.get("match") or {}).get("match_id"),
            }
        )
    baseline = build_evaluation_result(baseline_rows)["summary"]["sets"][
        "independent_evaluation"
    ]
    candidate = build_evaluation_result(candidate_rows)["summary"]["sets"][
        "independent_evaluation"
    ]
    baseline_rate = float(baseline["models"]["v2"]["hit_rate"])
    candidate_rate = float(candidate["models"]["v2"]["hit_rate"])
    drop_points = (baseline_rate - candidate_rate) * 100.0
    threshold = ImputationConfig().downstream_drop_gate_percentage_points
    accepted = drop_points <= threshold
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "completed",
        "source_revisions": source_revisions,
        "baseline": baseline,
        "impute_missing_true": candidate,
        "v2_hit_rate_drop_percentage_points": round(drop_points, 4),
        "maximum_allowed_drop_percentage_points": threshold,
        "accepted": accepted,
        "action": (
            "role_model_enabled"
            if accepted
            else "role_model_rejected_endpoint_uses_l0_fallback"
        ),
        "limitations": [
            "The next-touch hit rate is a descriptive downstream check, not scientific validation.",
            "Imputed positions remain tactical estimates even when the gate passes.",
        ],
    }
    role_model.setdefault("validation", {})["downstream_gate"] = payload
    role_model["validation"]["downstream_gate_passed"] = accepted
    write_role_imputer(role_path, role_model)
    output_dir = PROJECT_ROOT / "outputs" / "imputation"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "downstream-latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "downstream-latest.md").write_text(
        _markdown(payload), encoding="utf-8"
    )
    return payload


def _markdown(payload: dict) -> str:
    """Return a concise Chinese downstream-gate report."""
    baseline = payload["baseline"]["models"]["v2"]
    candidate = payload["impute_missing_true"]["models"]["v2"]
    return "\n".join(
        [
            "# StatsBomb 补位下游回归门槛",
            "",
            f"生成时间：{payload['generated_at']}",
            "",
            "| 场景 | 命中 | 样本 | v2 命中率 |",
            "|---|---:|---:|---:|",
            f"| 不补位 | {baseline['hits']} | {baseline['sample_count']} | {baseline['hit_rate'] * 100:.2f}% |",
            f"| 补位 | {candidate['hits']} | {candidate['sample_count']} | {candidate['hit_rate'] * 100:.2f}% |",
            "",
            f"命中率下降：{payload['v2_hit_rate_drop_percentage_points']:.2f} 个百分点；允许上限：{payload['maximum_allowed_drop_percentage_points']:.2f} 个百分点。",
            "",
            f"准入结果：{'通过' if payload['accepted'] else '未通过'}。",
            "",
            "该检查只描述模型内部一致性，不证明补位位置等同真实镜头外位置。",
            "",
        ]
    )


def main() -> None:
    """Run and print the compact downstream decision."""
    payload = run_downstream_gate()
    print(json.dumps({
        "accepted": payload["accepted"],
        "baseline_v2": payload["baseline"]["models"]["v2"],
        "candidate_v2": payload["impute_missing_true"]["models"]["v2"],
        "drop_percentage_points": payload["v2_hit_rate_drop_percentage_points"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
