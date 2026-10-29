"""Presentation parity with frozen actual-pass artifacts, without new research results."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = ('81f26dd0c73b35ecfbf8', '5ad41431ee0760790fb6', '1b40e8895a7d08f3e750')


def node_binary():
    """Use the configured local Node runtime without installing dependencies."""
    binary = os.getenv('NODE_BINARY') or shutil.which('node')
    if not binary:
        pytest.skip('Node unavailable')
    return binary


def test_display_contracts():
    """Exercise formulas, timing, missing states, scope and bilingual explanations."""
    subprocess.run([node_binary(), '--test', 'tests/pass_formula_reading.test.cjs'], cwd=ROOT, check=True, capture_output=True)


def test_no_extra_fetch_storage_or_private_links():
    """New prose consumes only already revealed packets and existing controls."""
    source = (ROOT / 'frontend/static/js/pass-formula-reading.js').read_text()
    for forbidden in ('fetch(', 'localStorage', 'sessionStorage', 'POST', 'innerHTML'):
        assert forbidden not in source
    page = (ROOT / 'frontend/templates/pressing_lab.html').read_text()
    assert page.index('pass-formula-reading.js') < page.index('pass-network.js')
    assert 'include "pass_formula_reading.html"' in page
    links = (ROOT / 'frontend/templates/network_example_links.html').read_text()
    assert 'passconcept=cut' in links and 'passconcept=paths' in links
    assert 'pff' not in links.lower() and 'reviewer_id' not in links


@pytest.mark.parametrize('case_id', CASES)
def test_every_archived_setting_and_path(case_id):
    """All three cases keep all ten settings, three rules and every frozen path."""
    path = ROOT / 'outputs/structure_diagnostics/20261021-pass-network-v1' / f'{case_id}.json'
    raw = path.read_bytes()
    script = r"""
const fs=require('fs'),vm=require('vm'),p=JSON.parse(fs.readFileSync(0,'utf8')),window={};
vm.runInNewContext(fs.readFileSync('frontend/static/js/pass-formula-reading.js','utf8'),{window});
let checked=0;
for(const c of p.comparisons)for(const n of c.networks)for(const [rule,v]of Object.entries(n.variants)){
 const d=window.PassFormulaReading.snapshot(p,c.evidence.comparison_id,n.parameters,rule,n.frame_index,0);
 if(JSON.stringify(d.topology)!==JSON.stringify(v)||!d.same||d.rows.length!==6)throw Error('Changed frozen values');
 for(let i=0;i<v.paths.length;i++){
  const a=window.PassFormulaReading.snapshot(p,c.evidence.comparison_id,n.parameters,rule,n.frame_index,i);
  if(JSON.stringify(a.path)!==JSON.stringify(v.paths[i]))throw Error('Changed path');
 }
 if(v.crosses_partition && v.edge_connectivity>v.crossing_count)throw Error('Invalid candidate cut');
 checked++;
}console.log(checked);
"""
    result = subprocess.run([node_binary(), '-e', script], cwd=ROOT, input=raw.decode(), text=True, capture_output=True, check=True)
    assert int(result.stdout) >= 30
    assert hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(raw).digest()
