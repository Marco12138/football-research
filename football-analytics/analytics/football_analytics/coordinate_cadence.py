"""Causal coordinate-update diagnostics, independent of any vendor or web framework."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
import math
from statistics import median

VERSION = "coordinate-cadence-v1"


@dataclass(frozen=True)
class CadenceConfig:
    """Seconds, metres per second, and past-only confirmation counts."""

    max_gap_seconds: float = 0.1
    jump_mps: float = 12.0
    confirmation_cycles: int = 3
    period_tolerance: float = 0.2
    recovery_updates: int = 2


def valid_xy(value: object) -> bool:
    """Accept only finite, non-boolean XY coordinates."""
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value)


class CoordinateCadence:
    """Track one identity/channel; repeated coordinates never prove physical stillness."""

    def __init__(self, config: CadenceConfig = CadenceConfig()) -> None:
        self.config = config
        self.previous: dict | None = None
        self.update_time: float | None = None
        self.steps = 0
        self.cycles: deque = deque(maxlen=config.confirmation_cycles)
        self.quarantined = False
        self.recovery = 0

    def push(self, *, time: float | None, frame: float | None, period: int | None,
             identity: str | None, xy: object, visibility: str) -> dict:
        """Consume one native row, without reading future coordinates or repairing input."""
        c, prev = self.config, self.previous
        row = dict(time=time, frame=frame, period=period, identity=identity, xy=xy, visibility=visibility)
        result = dict(status="start", repeated_xy=False, record_dt_seconds=None,
                      update_dt_seconds=None, record_rate_mps=None, update_rate_mps=None,
                      cadence_supported=False, suspected_jump=False, quality_hold=False,
                      break_reason=None, decision_rate_mps=None)
        reason = None
        valid_time = isinstance(time, (int, float)) and math.isfinite(time)
        if not valid_time or not valid_xy(xy) or not identity:
            reason = "missing_position_or_identity"
        elif prev:
            dt = time - prev["time"]
            result["record_dt_seconds"] = dt
            if period != prev["period"] or not 0 < dt <= c.max_gap_seconds or frame is None or prev["frame"] is None or frame-prev["frame"] != 1:
                reason = "clock_or_frame_gap"
            elif identity != prev["identity"]:
                reason = "identity_change"
            elif visibility != prev["visibility"]:
                reason = "visibility_change"
        if reason or not prev:
            self.cycles.clear(); self.steps = 0; self.update_time = time if valid_time else None
            self.quarantined = False; self.recovery = 0
            self.previous = row if valid_time and valid_xy(xy) and identity else None
            return result | {"status": reason or "start", "break_reason": reason or "start"}
        self.steps += 1
        dt = result["record_dt_seconds"]
        distance = math.dist(prev["xy"], xy)
        result["record_rate_mps"] = distance / dt
        if distance == 0:
            result.update(status="repeated_hold", repeated_xy=True,
                          quality_hold=self.quarantined,
                          break_reason="quality_hold" if self.quarantined else None)
        else:
            duration = time - self.update_time
            history = list(self.cycles)
            period_median = median([v for _, v in history]) if history else None
            supported = (len(history) == c.confirmation_cycles and 0 < duration <= c.max_gap_seconds
                         and all(steps == self.steps for steps, _ in history)
                         and all(abs(v/period_median-1) <= c.period_tolerance for _, v in history)
                         and abs(duration/period_median-1) <= c.period_tolerance)
            rate = distance/duration if supported else distance/dt
            suspect = visibility == "VISIBLE" and rate > c.jump_mps
            if suspect:
                self.quarantined = True; self.recovery = 0
            elif self.quarantined and visibility == "VISIBLE":
                self.recovery += 1
                if self.recovery >= c.recovery_updates:
                    self.quarantined = False
            result.update(status="suspected_jump" if suspect else "coordinate_update",
                          update_dt_seconds=duration, update_rate_mps=distance/duration,
                          cadence_supported=supported, decision_rate_mps=rate,
                          suspected_jump=suspect, quality_hold=self.quarantined,
                          break_reason="coordinate_jump" if suspect else "quality_hold" if self.quarantined else None)
            self.cycles.append((self.steps, duration)); self.steps=0; self.update_time=time
        if visibility != "VISIBLE":
            result["break_reason"] = "nonvisible_position"
        self.previous = row
        return result


def diagnose_frames(frames: list[dict], layer: str = "raw", jump_mps: float = 12.,
                    max_gap_seconds: float = .1) -> list[dict]:
    """Annotate all entities independently, retaining raw warnings in smoothed views."""
    states: dict = {}
    output = []
    for f in frames:
        entities = {}
        keys = set(states) | set(f["players"]) | {"__ball__"}
        for key in sorted(keys):
            channels = states.setdefault(key, {})
            p = f["players"].get(key, {})
            is_ball = key == "__ball__"
            readings = {}
            for name in sorted({"raw", layer}):
                detector = channels.setdefault(name, CoordinateCadence(CadenceConfig(max_gap_seconds=max_gap_seconds, jump_mps=40. if is_ball else jump_mps)))
                ball = (f.get("ball" if name == "raw" else "ball_smooth") or {}) if is_ball else {}
                readings[name] = detector.push(time=f["time"], frame=f["frame"], period=f["period"],
                    identity="__ball__" if is_ball else p.get("player_id"), xy=ball.get("xy") if is_ball else p.get(name),
                    visibility=ball.get("visibility", "UNKNOWN") if is_ball else p.get("visibility" if name == "raw" else "smooth_visibility", "UNKNOWN"))
            entities[key] = {"raw": readings["raw"], "selected": readings[layer],
                             "excluded_for_quality": any(r["quality_hold"] for r in readings.values())}
        output.append(entities)
    return output


def configuration() -> dict:
    """Return the versioned, source-independent default diagnostic policy."""
    return {"version": VERSION, **asdict(CadenceConfig())}
