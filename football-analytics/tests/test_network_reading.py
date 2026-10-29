"""Read-only formula-to-frame explanations; existing numerical results stay intact."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_network_reading_node_contracts():
    """Run ten browser-independent display, scope, math and missing-data contracts."""
    binary = os.getenv("NODE_BINARY") or shutil.which("node")
    if not binary:
        pytest.skip("Node is required for the display contracts")
    subprocess.run([binary, "--test", "tests/network_reading.test.cjs"], cwd=ROOT, check=True, capture_output=True)


def test_network_reading_has_no_fetch_or_review_storage():
    """The adapter consumes existing frame packets without requesting future evidence."""
    source = (ROOT / "frontend/static/js/network-reading.js").read_text()
    for forbidden in ("fetch(", "localStorage", "sessionStorage", "POST", "XMLHttpRequest", "innerHTML"):
        assert forbidden not in source
    page = (ROOT / "frontend/templates/pressing_lab.html").read_text()
    assert '{% include "network_reading.html" %}' in page
    assert page.index("network-reading.js") < page.index("pressing-lab.js")


def test_example_links_use_only_existing_public_counterexamples():
    """Concept links preserve the separate origin/reveal interaction."""
    html = (ROOT / "frontend/templates/network_example_links.html").read_text()
    for case_id in ("81f26dd0c73b35ecfbf8", "5ad41431ee0760790fb6", "1b40e8895a7d08f3e750"):
        assert case_id in html
    assert "network=1" in html and "concept=bridge" in html
    assert "pff" not in html.lower() and "reviewer_id" not in html
    assert "data-nav-en" in html


@pytest.mark.parametrize("case_id", ["81f26dd0c73b35ecfbf8", "5ad41431ee0760790fb6", "1b40e8895a7d08f3e750"])
def test_display_adapter_on_real_retained_origin(case_id):
    """Compare the adapter to the existing server calculation on three public clips."""
    from football_analytics.reception_network import reception_frame
    path = ROOT / "outputs/wide_pressure/20260928-wide-pressure-v1a/cases" / f"{case_id}.json"
    if not path.exists():
        pytest.skip("Public Metrica fixture unavailable")
    binary = os.getenv("NODE_BINARY") or shutil.which("node")
    if not binary:
        pytest.skip("Node is required for the adapter")
    original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    case = json.loads(path.read_text())
    index = next(i for i, f in enumerate(case["frames"]) if f["timestamp"] == case["timestamp"])
    row = reception_frame(case, index)
    script = r"""
const fs=require('fs'),vm=require('vm'),r=JSON.parse(fs.readFileSync(0,'utf8')),window={};
vm.runInNewContext(fs.readFileSync('frontend/static/js/network-reading.js','utf8'),{window});
const results=[];
for(const radius of [15,20])for(const e of r.networks[radius].edges){
 const s=window.NetworkReading.snapshot(r,'reception',e.id,radius);
 if(s.edge.distance_m!==e.distance_m||s.fullBridge!==e.is_bridge||s.row.timestamp!==r.timestamp)throw Error('Changed geometry');
 const original=e.source===r.carrier_id?r.ball_lanes.find(l=>l.receiver_id===e.target):e;
 if(JSON.stringify(s.near)!==JSON.stringify(original?.nearest_opponent||null))throw Error('Changed segment');
 results.push(e.id);
}console.log(JSON.stringify(results));
"""
    result = subprocess.run([binary, "-e", script], cwd=ROOT, input=json.dumps(row), text=True, capture_output=True, check=True)
    assert json.loads(result.stdout)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == original_hash
