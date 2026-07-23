"""Team sample profiles for the World Cup crossing research design."""

from __future__ import annotations

import pandas as pd


DEFAULT_SAMPLE_TEAMS = ["France", "Argentina", "England", "Brazil", "Morocco", "Japan"]


TEAM_PROFILES = {
    "France": {
        "team_cn": "法国",
        "profile_group": "传统强队",
        "style_tags": "转换进攻; 高个人能力; 决赛圈强队",
        "selection_reason": "传统强队代表，具备快速转换和边路个人突破能力。",
    },
    "Argentina": {
        "team_cn": "阿根廷",
        "profile_group": "传统强队 / 控球组织",
        "style_tags": "控球组织; 核心驱动; 中路与边路结合",
        "selection_reason": "传统强队代表，便于观察控球和核心组织下的边路传中价值。",
    },
    "England": {
        "team_cn": "英格兰",
        "profile_group": "传统强队 / 边路传中型",
        "style_tags": "边路传中; 定位球; 肋部推进",
        "selection_reason": "既是传统强队，也是边路传中和定位球进攻的典型比较对象。",
    },
    "Brazil": {
        "team_cn": "巴西",
        "profile_group": "传统强队 / 控球推进",
        "style_tags": "控球推进; 边路个人能力; 高压反抢",
        "selection_reason": "传统强队代表，边路个人能力强，适合对比传中与地面渗透。",
    },
    "Morocco": {
        "team_cn": "摩洛哥",
        "profile_group": "边路 / 反击型",
        "style_tags": "边路推进; 反击; 低位防守后转换",
        "selection_reason": "边路和转换特征明显，适合作为非传统强队的战术风格参照。",
    },
    "Japan": {
        "team_cn": "日本",
        "profile_group": "亚洲球队 / 高压转换",
        "style_tags": "高压; 快速转换; 弱势控球样本",
        "selection_reason": "亚洲球队代表，对中国语境有启发；适合观察弱势控球下的进攻威胁形成。",
    },
}


def build_team_metadata(teams: list[str] | None = None, match_counts: dict[str, int] | None = None) -> pd.DataFrame:
    """Build a team metadata table with tactical labels and sample match counts."""
    teams = teams or DEFAULT_SAMPLE_TEAMS
    match_counts = match_counts or {}
    rows = []
    for team in teams:
        profile = TEAM_PROFILES.get(team, {})
        rows.append(
            {
                "team": team,
                "team_cn": profile.get("team_cn", team),
                "profile_group": profile.get("profile_group", "待编码"),
                "style_tags": profile.get("style_tags", ""),
                "selection_reason": profile.get("selection_reason", ""),
                "group_stage_matches_in_sample": match_counts.get(team, 0),
            }
        )
    return pd.DataFrame(rows)

