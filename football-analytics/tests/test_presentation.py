"""Presentation contracts: no replacement of formulas, data, or task semantics."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from jinja2 import Environment, FileSystemLoader

from backend.app.model_guide import get_model_guide

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "frontend/static"


def node(script: str) -> dict:
    """Run deterministic display checks without a browser or personal database."""
    binary = os.getenv("NODE_BINARY") or shutil.which("node")
    if not binary:
        pytest.skip("Node is required for display expression validation")
    result = subprocess.run([binary, "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def test_all_guide_formulas_have_bilingual_readings_and_valid_mathml():
    result = node(r"""
const fs=require('fs'),vm=require('vm'),katex=require('./frontend/static/vendor/katex/0.16.22/katex.min.js');
const context={window:{},document:{readyState:'loading',addEventListener(){},body:{}},addEventListener(){},MutationObserver:class{observe(){}}};
vm.runInNewContext(fs.readFileSync('frontend/static/js/readable-math.js','utf8'),context);
const {chapters,extra}=context.window.ReadableMath;
for(const entry of [...Object.values(chapters).flat(),...Object.values(extra)]){
 if(entry.length!==3||!entry[1]||!entry[2]||/[\u4e00-\u9fff]/.test(entry[2]))throw Error('Incomplete translation');
 const html=katex.renderToString(entry[0],{output:'mathml',throwOnError:true,strict:'error',trust:false});
 if(!html.includes('<math')||html.includes('merror'))throw Error('Invalid math');
}
console.log(JSON.stringify(Object.fromEntries(Object.entries(chapters).map(([k,v])=>[k,v.length]))));
""")
    for chapter in get_model_guide()["chapters"]:
        assert result[chapter["id"]] == len(get_model_guide(chapter=chapter["id"])["chapter"]["formula"])


def test_metric_numerators_and_denominators_are_human_readable_in_both_languages():
    result = node(r"""
const fs=require('fs'),vm=require('vm'),context={window:{},addEventListener(){}};
vm.runInNewContext(fs.readFileSync('frontend/static/js/team-formulas.js','utf8'),context);
const {definitions,quantities}=context.window.TeamFormula;
let count=0;for(const items of Object.values(definitions))for(const d of Object.values(items)){
 for(const q of [d[1],d[2]])if(!quantities[q]?.every(Boolean))throw Error(q);
 count++;
}console.log(JSON.stringify({count}));
""")
    assert result["count"] == 24


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_guide_disclosures_retain_proof_and_boundary(lang):
    env = Environment(loader=FileSystemLoader(ROOT / "frontend/templates"), autoescape=True)
    html = env.get_template("model_guide.html").render(
        lang=lang, guide=get_model_guide(lang, "bridge-scope"), t=lambda k:k,
        deployment={"serverless":False}, build_info={}, i18n_payload="{}")
    assert '<details open' not in html
    assert 'class="chapter-disclosure"' in html
    assert 'id="derivation"' in html and 'class="mg-boundary"' in html
    assert 'data-math-chapter="bridge-scope"' in html
    assert 'pff-local?' not in html
    assert 'data-section-src' not in html


@pytest.mark.parametrize("template,count", [("team_style.html",7),("strong_null_research.html",6)])
def test_optional_modules_are_deferred_without_changing_endpoints(template,count):
    html = (ROOT / "frontend/templates" / template).read_text()
    deferred = re.findall(r'<script type="text/plain" data-section-src="([^"]+)" data-sections="([^"]+)"',html)
    assert len(deferred) == count
    for src, _ in deferred:
        assert (ROOT / "frontend" / src.split("?")[0].lstrip("/")).is_file()
    assert 'data-section-src' in html and 'content-section' in html


def test_lazy_loading_has_deep_links_retry_and_no_write_or_state_calls():
    script = (STATIC / "js/research-sections.js").read_text()
    assert "hashchange" in script and "decodeURIComponent" in script
    assert "entry.promise=null" in script and "section-load-error" in script
    assert "localStorage" not in script and "fetch(" not in script
    assert "POST" not in script and "task.status" not in script
    assert "feature_case" in script and "cross_case" in script


def test_mobile_navigation_has_keyboard_and_language_support():
    script = (STATIC / "js/navigation.js").read_text()
    template = (ROOT / "frontend/templates/base.html").read_text()
    assert "Escape" in script and "ArrowDown" in script
    assert 'aria-controls="primary-nav"' in template
    assert 'data-nav-zh=' in template and 'data-nav-en=' in template
    assert "pff_local_available" in template
    assert "cloud_writes_enabled" in template


def test_local_math_assets_match_public_and_do_not_use_runtime_cdn():
    for name in ["katex.min.js", "LICENSE"]:
        assert (STATIC / "vendor/katex/0.16.22" / name).read_bytes() == (ROOT / "public/static/vendor/katex/0.16.22" / name).read_bytes()
    assert "https://" not in (STATIC / "js/readable-math.js").read_text()


@pytest.mark.parametrize("name",["readable-math.js","historical-math.js","research-sections.js","navigation.js","team-context.js","team-style.js","temporal-response.js","residual-diagnostics.js"])
def test_display_javascript_syntax(name):
    binary = os.getenv("NODE_BINARY") or shutil.which("node")
    if not binary:
        pytest.skip("Node unavailable")
    subprocess.run([binary,"--check",str(STATIC / "js" / name)],check=True,capture_output=True)


def test_historical_readings_are_bilingual_and_strict_mathml():
    result = node(r"""
const fs=require('fs'),vm=require('vm'),katex=require('./frontend/static/vendor/katex/0.16.22/katex.min.js');
const context={window:{},document:{readyState:'loading',addEventListener(){}},addEventListener(){}};
vm.runInNewContext(fs.readFileSync('frontend/static/js/historical-math.js','utf8'),context);
const {definitions,groups}=context.window.HistoricalMath;
for(const [key,entry] of Object.entries(definitions)){
 if(entry.length!==3||!/[\u4e00-\u9fff]/.test(entry[1])||!entry[2]||/[\u4e00-\u9fff]/.test(entry[2]))throw Error(key);
 const html=katex.renderToString(entry[0],{output:'mathml',throwOnError:true,strict:'error',trust:false});
 if(!html.includes('<math')||html.includes('merror'))throw Error(key);
}
const used=new Set();for(const [key,group] of Object.entries(groups)){
 if(!group[0]||!group[1]||/[\u4e00-\u9fff]/.test(group[1]))throw Error(key);
 for(const entry of group[2]){if(!definitions[entry])throw Error(entry);used.add(entry);}
}
if(used.size!==Object.keys(definitions).length)throw Error('Unreachable definition');
console.log(JSON.stringify({definitions:Object.keys(definitions).length,groups:Object.keys(groups)}));
""")
    assert result["definitions"] == 31
    templates = ROOT / "frontend/templates"
    used = set()
    for path in templates.glob("*.html"):
        used.update(re.findall(r'data-history-math="([^"]+)"', path.read_text()))
    assert used == set(result["groups"])


@pytest.mark.parametrize("template", [
    "research_diagnostics.html", "target_diagnostics.html", "temporal_response.html",
    "residual_diagnostics.html", "clock_audit.html", "strong_null_research.html",
    "marking_research.html", "rare_action.html", "team_style.html", "pass_network_panel.html",
])
def test_historical_pages_keep_display_definitions_separate(template):
    html = (ROOT / "frontend/templates" / template).read_text()
    assert 'data-history-math=' in html
    assert 'data-history-math' not in re.sub(r'<div data-history-math="[^"]+"></div>', '', html)
    for zh, en in re.findall(r'data-nav-zh="([^"]+)" data-nav-en="([^"]+)"', html):
        assert re.search(r"[\u4e00-\u9fff]", zh)
        assert en and not re.search(r"[\u4e00-\u9fff]", en)


def test_historical_display_does_not_fetch_rewrite_results_or_save_opinions():
    script = (STATIC / "js/historical-math.js").read_text()
    for forbidden in ("fetch(", "localStorage", "sessionStorage", "POST", "XMLHttpRequest", "innerHTML", "eval("):
        assert forbidden not in script
    assert "data-history-math" in script
    assert "i18n:changed" in script and "expressions.has(key)" in script
    assert "dataset.userContent" in script
    assert "detail.open=wasOpen" in (STATIC / "js/readable-math.js").read_text().replace(" ", "")


def test_new_dynamic_readings_have_matching_english_catalog_entries():
    texts = {}
    for filename in ("research.json", "research-dynamic.json"):
        texts.update(json.loads((STATIC / "i18n" / filename).read_text()))
    for phrase in ("共享线性时间修正", "共享二次时间修正", "强基线 → 线性时间修正",
                   "强基线 → 二次时间修正", "线性时间修正 → 二次时间修正",
                   "设定的目标强度", "权重绝对误差之和"):
        assert texts[phrase] and not re.search(r"[\u4e00-\u9fff]", texts[phrase])
