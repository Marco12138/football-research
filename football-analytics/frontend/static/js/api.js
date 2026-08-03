async function apiFetch(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const message = payload?.error?.message || payload?.detail || payload || `HTTP ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

function statusPill(status) {
  const key = {
    queued: "status.queued",
    running: "status.running",
    completed: "status.completed",
    failed: "status.failed",
  }[status];
  const label = key ? t(key) : status;
  return `<span class="status-pill ${status}">${label}</span>`;
}

function formatRate(value) {
  return value === null || value === undefined
    ? t("common.insufficientData")
    : `${(value * 100).toFixed(1)}%`;
}

function formatDate(value) {
  if (!value) return t("common.insufficientData");
  const locale = (window.currentLang?.() || "zh-CN") === "en" ? "en-US" : "zh-CN";
  return new Date(value).toLocaleString(locale);
}

// --- Shared label mapping helpers -----------------------------------------
// The analytics pipeline emits a finite set of Chinese labels (categories,
// reason labels, stage labels, chart titles, segment labels). These helpers
// map them onto dictionary keys so both languages render full sentences.

function categoryLabel(value) {
  const key = {
    goal: "category.goal",
    turnover_shot: "category.turnover_shot",
    shot: "category.shot",
    set_piece: "category.set_piece",
    final_third_entry: "category.final_third_entry",
    progressive_pass: "category.progressive_pass",
    other: "category.other",
    "进球": "category.goal",
    "失误导致射门": "category.turnover_shot",
    "射门": "category.shot",
    "定位球": "category.set_piece",
    "进入进攻三区": "category.final_third_entry",
    "渐进传球": "category.progressive_pass",
    "关键事件": "category.other",
  }[value];
  return key ? t(key) : value;
}

function reasonLabel(value) {
  const xgMatch = /^数据源 xG ([\d.]+)$/.exec(value || "");
  if (xgMatch) return t("reason.shot_xg_value", {xg: xgMatch[1]});
  const key = {
    "进球事件": "reason.goal",
    "形成射门": "reason.shot",
    "数据源 xG 反映机会质量": "reason.shot_xg",
    "对手失误后15秒内形成射门": "reason.turnover_leading_to_shot",
    "传球明显向球门推进": "reason.progressive_pass",
    "传球进入进攻三区": "reason.final_third_entry",
    "该控球链最终形成射门": "reason.possession_ends_in_shot",
    "定位球机会": "reason.set_piece",
    "可观测场面控制力变化明显": "reason.interaction_field_change",
  }[value];
  return key ? t(key) : value;
}

// Translate the deterministic moment summary without losing the embedded
// reason labels; both server variants become full-sentence translations.
function momentSummaryLabel(value, reasonLabels = []) {
  if (!value) return t("moment.reviewDefault");
  if (value === "当前事件缺少足够证据形成推荐回看理由。") {
    return t("momentSummary.empty");
  }
  const match = /^建议优先回看：(.+)。$/.exec(value);
  if (match) {
    const reasons = match[1].split("、").map((item) => reasonLabel(item));
    const joiner = (window.currentLang?.() || "zh-CN") === "en" ? ", " : "、";
    return t("momentSummary.review", {reasons: reasons.join(joiner)});
  }
  return value;
}

function eventDetailLabel(value) {
  const key = {
    Goal: "eventDetail.Goal",
    Saved: "eventDetail.Saved",
    "Off T": "eventDetail.Off T",
    Blocked: "eventDetail.Blocked",
    Wayward: "eventDetail.Wayward",
    Post: "eventDetail.Post",
    Pass: "eventDetail.Pass",
    Miscontrol: "eventDetail.Miscontrol",
    Dispossessed: "eventDetail.Dispossessed",
    Error: "eventDetail.Error",
    "结果未知": "playerEvent.outcomeUnknown",
    "对手完成突破": "playerEvent.dribbleCompleted",
    "角球": "eventDetail.corner",
    "任意球": "eventDetail.freeKick",
  }[value];
  return key ? t(key) : value;
}

function eventTypeLabel(value) {
  const key = {
    Pass: "eventType.Pass",
    Shot: "eventType.Shot",
    Carry: "eventType.Carry",
    Dribble: "eventType.Dribble",
    Pressure: "eventType.Pressure",
    Miscontrol: "eventType.Miscontrol",
    Dispossessed: "eventType.Dispossessed",
    "Ball Receipt*": "eventType.Ball Receipt*",
    "Goal Keeper": "eventType.Goal Keeper",
  }[value];
  return key ? t(key) : value;
}

function stageLabel(value) {
  const key = {
    build_up: "stage.build_up",
    pressure: "stage.pressure",
    recovery: "stage.recovery",
    progression: "stage.progression",
    final_pass: "stage.final_pass",
    shot: "stage.shot",
    goal: "stage.goal",
    "后场出球": "stage.build_up",
    "压迫": "stage.pressure",
    "拦截或球权恢复": "stage.recovery",
    "向前推进": "stage.progression",
    "最后一传": "stage.final_pass",
    "射门": "stage.shot",
    "进球": "stage.goal",
  }[value];
  return key ? t(key) : value;
}

function playerEventLabel(value) {
  const key = {
    "射门": "playerEvent.shot",
    "被过": "playerEvent.beaten",
    "失误": "playerEvent.error",
  }[value];
  return key ? t(key) : value;
}

function passDirectionLabel(value) {
  const key = {
    "向前": "player.direction.forward",
    "横向": "player.direction.lateral",
    "向后": "player.direction.backward",
  }[value];
  return key ? t(key) : value;
}

function halfLabel(value) {
  const key = {
    "上半场": "segment.first_half",
    "下半场": "segment.second_half",
  }[value];
  return key ? t(key) : value;
}

// Segment labels look like "全场", "自定义时段 | 0秒-2700秒, 控球回合 5" or
// "连续位置片段 · 120 帧". Translate the base label and the detail fragments.
function segmentLabel(value) {
  if (!value) return value;
  const clipMatch = /^连续位置片段 · (\d+) 帧$/.exec(value);
  if (clipMatch) {
    return t("segment.trackingClipFrames", {frames: clipMatch[1]});
  }
  const [base, detailRaw] = value.split(" | ");
  const baseKey = {
    "全场": "segment.full_match",
    "上半场": "segment.first_half",
    "下半场": "segment.second_half",
    "自定义时段": "segment.custom",
    "连续位置片段": "segment.tracking_clip",
  }[base];
  if (!baseKey) return value;
  const translatedBase = t(baseKey);
  if (!detailRaw) return translatedBase;
  const details = detailRaw.split(", ").map((detail) => {
    const range = /^(\d+)秒-(.+)$/.exec(detail);
    if (range) {
      const isEn = (window.currentLang?.() || "zh-CN") === "en";
      const end = range[2] === "结束"
        ? t("segment.rangeEnd")
        : (isEn ? `${range[2].replace("秒", "")}s` : range[2]);
      const start = isEn ? `${range[1]}s` : `${range[1]}秒`;
      return t("segment.range", {start, end});
    }
    const possession = /^控球回合 (\d+)$/.exec(detail);
    if (possession) return t("segment.possessionDetail", {id: possession[1]});
    return detail;
  });
  return `${translatedBase} | ${details.join(", ")}`;
}

function dataLevelLabel(value) {
  const key = {
    events: "dataLevel.events",
    events_and_freeze_frames: "dataLevel.events_and_freeze_frames",
    continuous_tracking: "dataLevel.continuous_tracking",
    aggregate_statistics: "dataLevel.aggregate_statistics",
  }[value];
  return key ? t(key) : (value || t("common.insufficientData"));
}

function calibrationSourceLabel(value) {
  const key = {
    tracking: "calibration.tracking",
    position_prior: "calibration.position_prior",
    global_default: "calibration.global_default",
  }[value];
  return key ? t(key) : t("common.insufficientData");
}

function frameSourceLabel(value) {
  const key = {
    tracking: "frameSource.tracking",
    statsbomb_360: "frameSource.statsbomb_360",
    embedded_shot_freeze_frame: "frameSource.embedded_shot_freeze_frame",
    continuous_tracking: "frameSource.tracking",
  }[value];
  if (key) return t(key);
  return value ? String(value) : t("frameSource.default");
}

function feedbackRatingLabel(value) {
  const key = {
    matches_tactical_intuition: "rating.matches_tactical_intuition",
    partially_matches: "rating.partially_matches",
    does_not_match: "rating.does_not_match",
    insufficient_data: "rating.insufficient_data",
  }[value];
  return key ? t(key) : value;
}

const CHART_TITLE_KEYS = {
  "Event map": "chart.eventMap",
  "Football event map": "chart.eventMap",
  "足球场事件图": "chart.eventMap",
  "Touch heatmap": "chart.touchHeatmap",
  "Touch proxy heatmap": "chart.touchHeatmap",
  "触球热力图": "chart.touchHeatmap",
  "Pass network": "chart.passNetwork",
  "Completed-pass network": "chart.completedPassNetwork",
  "成功传球网络": "chart.completedPassNetwork",
  "Shot map": "chart.shotMap",
  "射门图": "chart.shotMap",
  "Interaction Field v1": "chart.interactionField",
  "场面控制力分布": "chart.interactionField",
};

function chartTitleLabel(value) {
  const key = CHART_TITLE_KEYS[value];
  return key ? t(key) : value;
}

const CHART_DESCRIPTION_KEYS = {
  "Event map": "chart.eventMapDesc",
  "Football event map": "chart.eventMapDesc",
  "足球场事件图": "chart.eventMapDesc",
  "Touch heatmap": "chart.touchHeatmapDesc",
  "Touch proxy heatmap": "chart.touchHeatmapDesc",
  "触球热力图": "chart.touchHeatmapDesc",
  "Pass network": "chart.passNetworkDesc",
  "Completed-pass network": "chart.passNetworkDesc",
  "成功传球网络": "chart.passNetworkDesc",
  "Shot map": "chart.shotMapDesc",
  "射门图": "chart.shotMapDesc",
  "Interaction Field v1": "chart.interactionFieldDesc",
  "场面控制力分布": "chart.interactionFieldDesc",
};

function chartDescriptionLabel(title, fallback) {
  const key = CHART_DESCRIPTION_KEYS[title];
  return key ? t(key) : fallback;
}

const LIMITATION_KEYS = {
  "Touch counts are event-based proxies rather than optical tracking touches.":
    "limitation.touchProxy",
  "This revision describes one selected interval and does not establish long-term player ability.":
    "limitation.intervalOnly",
  "The rule-based summary does not use a generative AI model.":
    "limitation.ruleSummary",
  "This is a scalar influence model, not a physical fluid-flow field.":
    "limitation.scalarModel",
  "StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.":
    "limitation.freezeNotTracking",
  "Speed and orientation weights have no effect when those observations are absent.":
    "limitation.speedWeights",
  "The model has not been calibrated as a professional player-evaluation standard.":
    "limitation.notCalibrated",
  "StatsBomb 360 was not supplied; position and Interaction Field views are unavailable.":
    "limitation.no360",
  "Lineups were not supplied; the player list is inferred from event actors.":
    "limitation.noLineups",
};

function limitationLabel(value) {
  const knownKey = LIMITATION_KEYS[value];
  if (knownKey) return t(knownKey);
  if (value.includes("event-time freeze")) return t("limitation.eventTimeFreeze");
  if (value.includes("scalar pitch-control estimate")) return t("limitation.scalarEstimate");
  if (value.includes("calculated independently")) return t("limitation.independentFrames");
  if (value.includes("non-actor freeze-frame points")) return t("limitation.anonymousPoints");
  if (value.includes("not inferred from anonymous")) return t("limitation.noAnonymousInference");
  if (value.includes("Global movement defaults")) return t("limitation.globalDefaults");
  if (value.includes("broadcast-view extrapolations")) return t("limitation.broadcastExtrapolation");
  const visibleMatch = /Only (\d+) of 22 expected on-field players are visible/.exec(value);
  if (visibleMatch) return t("limitation.visiblePlayers", {count: visibleMatch[1]});
  const reachMatch = /At (\d+) grid cells all players exceeded max_reach/.exec(value);
  if (reachMatch) return t("limitation.maxReach", {count: reachMatch[1]});
  if (value.includes("imputation was requested but not applied")) return t("limitation.imputationSkipped");
  if (value.includes("tactical position estimates")) return t("limitation.tacticalEstimates");
  if (value.includes("Role imputer library is unavailable")) return t("limitation.roleImputerMissing");
  if (value.includes("StatsBomb downstream gate")) return t("limitation.statsbombGate");
  if (value.includes("velocity") || value.includes("speed")) return t("limitation.velocity");
  if (value.includes("orientation") || value.includes("direction")) return t("limitation.orientation");
  return value;
}

// Rebuild the deterministic rule-based findings client-side so the English
// UI shows full-sentence translations instead of the server Chinese text.
// Mirrors build_rule_summary in analytics/football_analytics/reporting/report.py.
function localizedFindings(result) {
  if ((window.currentLang?.() || "zh-CN") !== "en") return result.summary || [];
  const findings = [];
  const percent = (value) => `${(value * 100).toFixed(1)}%`;
  const teams = result.metrics?.teams || [];
  if (teams.length >= 2) {
    const [first, second] = teams;
    const firstRate = first.pass_completion_rate;
    const secondRate = second.pass_completion_rate;
    if (firstRate !== null && firstRate !== undefined
        && secondRate !== null && secondRate !== undefined) {
      const leader = firstRate >= secondRate ? first : second;
      const other = leader === first ? second : first;
      findings.push(t("findings.passLeader", {
        leader: leader.team,
        leaderRate: percent(leader.pass_completion_rate),
        other: other.team,
        difference: percent(Math.abs(firstRate - secondRate)),
      }));
    }
    const xgValues = [first.xg, second.xg];
    if (xgValues.every((value) => value !== null && value !== undefined)) {
      const leader = first.xg >= second.xg ? first : second;
      const other = leader === first ? second : first;
      findings.push(t("findings.xg", {
        leader: leader.team,
        leaderXg: Number(leader.xg).toFixed(2),
        other: other.team,
        otherXg: Number(other.xg).toFixed(2),
      }));
    }
    const progressiveLeader =
      (first.progressive_passes || 0) >= (second.progressive_passes || 0) ? first : second;
    findings.push(t("findings.progression", {
      team: progressiveLeader.team,
      progressive: progressiveLeader.progressive_passes || 0,
      entries: progressiveLeader.final_third_entries || 0,
    }));
    const dangerRows = teams.filter(
      (team) => (team.turnovers_leading_to_shot || 0) > 0,
    );
    if (dangerRows.length) {
      const danger = dangerRows.reduce((best, team) =>
        team.turnovers_leading_to_shot > best.turnovers_leading_to_shot ? team : best,
      );
      findings.push(t("findings.turnover", {
        team: danger.team,
        count: danger.turnovers_leading_to_shot,
      }));
    }
  }
  const field = result.interaction_field || {};
  if (field.available && field.summary) {
    findings.push(t("findings.pitchControl", {
      home: percent(field.summary.home_advantage_area_rate),
      away: percent(field.summary.away_advantage_area_rate),
      frames: field.frame_count_used,
    }));
  } else {
    findings.push(t("findings.noField"));
  }
  return findings.slice(0, 5);
}
