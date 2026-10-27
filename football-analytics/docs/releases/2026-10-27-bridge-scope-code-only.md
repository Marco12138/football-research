# Bridge-scope code-only release

## Scope

Release ID: `20261027-bridge-scope-code-only-v1`. Built from a clean checkout of
`f54cfde`, not the user's dirty working directory. The independent onboarding
redesign remains uncommitted in its original workspace; this release only adds a
separate review at `docs/site-onboarding-review-2026-10-27.md`.

Included: full-eligible versus two-hop bridge scopes; dynamic membership,
coordinate and radius diagnostics; retrospective pre-pass comparisons; existing
local optional spatial overlays; bilingual public mathematical explanation.
Existing reception-network response fields remain unchanged; `bridge_scopes` is
additive. Cache revision identity includes the new graph-scope implementation.

The new local endpoints remain behind the existing localhost/non-serverless guard:
`/api/football/research/pff-local/cases/{case_id}/dynamics`, `/space`, `/pass-audit`.
Public access is expected to return 404. No review writes or automatic judgments
are added. Public reading starts at `/research/models?chapter=bridge-scope`.

## Publication boundary

PFF authorization is still unconfirmed. No PFF observations, clips, case-level
results, audit exports, screenshots, personal practice records or human reviews
are included in Git or the upload. Synthetic fixtures are used in committed tests.
All previously approved frozen datasets, research outputs and compressed replay
digests remain unchanged. The manifest changes only explicit code/method paths;
default-deny app/root upload rules are regenerated from that manifest.

The bridge example in the public explanation is a synthetic seven-node cycle.
It is not the French match example. Scope changes cannot establish defensive
success, and a graph bypass is not a physically feasible passing sequence.
Historical unverified experiments, unavailable states and degenerate cuts remain.

## Local verification

Commands used in the isolated app checkout:

```sh
env PYTHONPATH=/tmp/fia-bridge-scope-deps:/tmp/fia-event-geometry-deps NODE_BINARY=/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m pytest tests -q --junitxml=/tmp/fia-bridge-public-regression-final.xml
python scripts/public_release.py rules
git diff --check
```

Regression: 779 collected, 766 passed, 13 skipped, no failures. The skips require
private PFF excerpts deliberately absent from this clean public checkout. They
are not claimed as executed real-data tests. Existing AnyIO deprecation warning
remains. Initial environment collection lacked NetworkX; pinned isolated
dependencies resolved it. An initial run correctly rejected stale release hashes;
updating only reviewed paths resolved the manifest failure. No assertion or
failure history was removed.

Deployment verification and immutable deployment identifiers are appended only
after the candidate is tested and promoted. No new scientific run, research-gate
change, model fitting or default model upgrade occurs in this release.
