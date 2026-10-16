"""Local practice contrasts, not optimal-action or football-intelligence scores."""
from __future__ import annotations

import math
from . import player_view as pv

VERSION = "decision-game-v1"
SPECIAL_CHOICES = {"hold", "uncertain"}


def question(case: dict) -> dict:
    """Build simultaneous choices from the pause frame without reading future labels."""
    packet = pv.origin_packet(case)
    frame = packet["frames"][-1]
    carrier = next(p for p in frame["players"] if p["id"] == packet["carrier_id"])
    teammates = sorted((p for p in frame["players"] if p["team"] == carrier["team"] and p["id"] != carrier["id"]),
                       key=lambda p: (packet["roster"][p["id"]].get("number") or 999, p["id"]))
    choices = [{"id": p["id"], "letter": chr(65+i), "name": packet["roster"][p["id"]]["name"],
                "number": packet["roster"][p["id"]].get("number"), "position_source": p["position_source"]}
               for i, p in enumerate(teammates)]
    value = {"case_id": case["case_id"], "run_id": case["run_id"], "revision": case["revision"],
             "version": VERSION, "source": case["source"], "match_id": case["match_id"],
             "t0": case["t0"], "carrier_id": carrier["id"], "carrier_name": packet["roster"][carrier["id"]]["name"],
             "options": choices, "origin_sha256": pv.content_hash(packet)}
    return value | {"input_sha256": pv.content_hash(value)}


def comparison(case: dict, selected: str) -> dict:
    """Reveal the supplier target and same-choice-set geometric comparators after a choice."""
    q = question(case)
    ids = {o["id"] for o in q["options"]}
    if selected not in ids | SPECIAL_CHOICES:
        raise ValueError("选择不属于当前帧的队友名单。")
    packet = pv.origin_packet(case); frame = packet["frames"][-1]
    people = {p["id"]: p for p in frame["players"]}; carrier = people[packet["carrier_id"]]
    defenders = [p for p in people.values() if p["team"] != carrier["team"]]
    ball = frame["ball"]; rows = []
    sign = next(t["attack_sign"] for t in packet["teams"] if t["id"] == carrier["team"])
    for option in q["options"]:
        p = people[option["id"]]
        available = pv.valid_xy(ball) and bool(defenders)
        rows.append(option | {"distance_m": pv.distance(carrier, p),
            "lane_clearance_m": min(pv.segment_distance(d, ball, p) for d in defenders) if available else None,
            "receiver_clearance_m": min(pv.distance(d, p) for d in defenders) if defenders else None,
            "forward_m": sign*(p["x"]-carrier["x"]),
            "center_m": abs(carrier["y"]-packet["pitch"]["width"]/2)-abs(p["y"]-packet["pitch"]["width"]/2)})
    targets = [o for o in case.get("outcome", {}).get("options", []) if o.get("targeted") is True]
    target = targets[0] if len(targets) == 1 else None
    target_id = str(target["id"]) if target else None
    supported = target_id in ids
    scored = supported and selected not in SPECIAL_CHOICES
    rules = []
    for key, title, maximize in [("lane_clearance_m", "线路净空最大", True),
                                 ("receiver_clearance_m", "接应点净空最大", True), ("distance_m", "最近接应人", False)]:
        valid = [r for r in rows if r[key] is not None]
        best = (max if maximize else min)((r[key] for r in valid), default=None)
        tied = [r["id"] for r in valid if math.isclose(r[key], best, rel_tol=0, abs_tol=1e-9)] if valid else []
        rules.append({"id": key, "label": title, "player_ids": tied,
                      "agreement_credit": (1/len(tied) if target_id in tied else 0.) if supported and tied else None})
    return {"case_id": case["case_id"], "version": VERSION, "selected_id": selected,
            "actual_player_id": target_id, "actual_name": target.get("name") if target else None,
            "label_source": case.get("outcome", {}).get("source", "unknown"),
            "received": target.get("received") if target else None,
            "lead_to_shot": target.get("lead_to_shot") if target else None,
            "status": "comparable" if supported else "label_unavailable_or_outside_current_choices",
            "scored": scored, "agreement": (selected == target_id) if scored else None,
            "random_credit": 1/len(ids) if supported and ids else None,
            "rules": rules, "options": rows,
            "limitations": ["这是已知发生过传球的固定案例练习，不是全动作选择实验。",
                            "与实际选择一致不等于选择更优；未选动作没有可验证结果。",
                            "供应商结果标签为事后参照；画面无同步视频，含供应商重建坐标。"]}
