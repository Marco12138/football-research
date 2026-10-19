"""Regression checks for complete research presentation translations."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
CATALOGS = ("research.json", "research-replay.json", "research-dynamic.json")


@pytest.mark.parametrize("filename", CATALOGS)
def test_catalog_placeholders_and_language(filename: str) -> None:
    """Every reviewed English template retains the same named value slots."""
    pairs = json.loads((ROOT / "frontend/static/i18n" / filename).read_text(), object_pairs_hook=list)
    assert len({key for key, _ in pairs}) == len(pairs), "Duplicate translation key"
    for source, target in pairs:
        assert source and target
        assert not re.search(r"[\u4e00-\u9fff]", target), source
        assert set(re.findall(r"\{\w+\}", source)) == set(re.findall(r"\{\w+\}", target)), source


def test_research_catalog_in_shared_bootstrap() -> None:
    """Server and browser receive the same legacy research definitions."""
    from backend.app.i18n import load_messages, bootstrap_payload
    load_messages.cache_clear()
    for filename in CATALOGS:
        catalog = json.loads((ROOT / "frontend/static/i18n" / filename).read_text())
        for source, english in catalog.items():
            assert load_messages()["literal." + source] == {"zh-CN": source, "en": english}
    assert r"<\/" in bootstrap_payload() or "</" not in bootstrap_payload()


def test_template_runtime_keeps_numbers_and_roundtrips() -> None:
    """Test dynamic nested labels without requesting APIs or writing opinions."""
    node = os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node:
        pytest.skip("Node runtime not available")
    subprocess.run([node, str(ROOT / "tests/research_i18n_runtime.cjs")], cwd=ROOT, check=True)


def test_embedded_game_uses_language_without_restarting() -> None:
    """Changing language sends a message, not a new case or future-data request."""
    game = (ROOT / "frontend/static/js/decision-game.js").read_text()
    player = (ROOT / "frontend/static/js/player-view.js").read_text()
    assert "lang=${window.currentLang()}&game=1" in game
    assert "send('language',{lang:window.currentLang()})" in game
    assert "message.type==='decision-game:language'" in player
    assert "opinion.dataset.userContent='true'" in player


def test_scientific_limits_remain_explicit() -> None:
    """English must not upgrade failed gates, blind reviews or observed trajectories."""
    catalog = {}
    for filename in CATALOGS:
        catalog.update(json.loads((ROOT / "frontend/static/i18n" / filename).read_text()))
    assert "not component decompositions" in catalog["A/B/C 不互换，任何增益差值都不是成分分解。"]
    assert "Not passed" in catalog["未通过 / 待完成"]
    assert "not necessarily a take-on" in catalog["持球推进，不自动等于过人"]
    assert "not provider-error calibration" in catalog["合成噪声为预先指定压力测试，非供应商误差标定；Metrica预处理未知。"]
