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

## Published verification

Promoted without rebuilding to https://football-research-neon.vercel.app on
2026-10-27. Exact runtime source: `978efafc2f4c1c7409eeac83fe1ea65778fa4668`.
Deployment: `dpl_DzpQidCh1pQ1w619BZKNiEvdTDxh`, immutable URL:
https://football-research-qbhk7f5pi-marco12138s-projects.vercel.app.
GitHub main was fast-forwarded non-forcibly from `f54cfde` to `978efaf`.
This later documentation-only receipt does not change the approved runtime.

| Verification | Result |
| --- | --- |
| Full local suite, final rerun | 766 passed, 13 private-data skips, zero failures |
| Exact candidate smoke checks | 42 passed; no opinion/practice writes |
| Immutable function | 230,688,650 bytes; passes 232,783,872-byte gate |
| Approved runtime application files | 1,181/1,181 verified; no unexpected/private files |
| Manifest SHA-256 | `fc17f4219439986859c1de304bc99f48a450185d47ce3affef744c111207a173` |
| Existing frozen dataset/output hashes | All unchanged |
| PFF catalog, page, dynamics, pass-audit, space | HTTP 404 on candidate |
| Public review access | HTTP 403 |
| Chinese/English reports and existing PDF downloads | HTTP 200; PDF hashes match |
| Production alias receipt | Matches the exact verified candidate manifest |

The [Linux build and privacy gate](https://github.com/Marco12138/football-research/actions/runs/40595681416)
passed on the release branch. Main independently triggers the same workflow.

Browser QA covered the exact candidate through a temporary localhost forwarding
server using the existing CLI authentication, without changing deployment
protection. It forwarded reads and only the existing fixed machine-record
confirmation; the production implementation of that confirmation performs no
write. All review submissions remained disabled. The temporary proxy had one
transient script-fetch delay, resolved by reloading; it is not a deployed component.
The direct public URL was then opened and inspected after promotion.

Checked desktop and 390-pixel mobile layouts, both language bodies and formula
wrapping, existing Metrica case `5ad41431ee0760790fb6`, 15/20 m switching and native
next-frame movement. Page width stayed within the mobile viewport. No application
console errors occurred; an earlier Vercel login-page Google authentication warning
is unrelated. No private PFF image is used in browser release evidence. The
existing footer source-commit label remains unavailable for the staged upload;
the immutable deployment and hash receipt above identify the actual published code.

Executed release commands, in addition to local verification:

```sh
git push -u origin codex/bridge-scope-public
gh workflow run public-release-checks.yml --repo Marco12138/football-research --ref codex/bridge-scope-public
python football-analytics/scripts/public_release.py stage --ref 978efaf --destination /tmp/fia-bridge-public-20261027
python football-analytics/scripts/public_release.py init-build --destination /tmp/fia-bridge-public-20261027
vercel deploy --prod --skip-domain --scope marco12138s-projects --yes
python football-analytics/scripts/verify_public_candidate.py --url https://football-research-qbhk7f5pi-marco12138s-projects.vercel.app --vercel /tmp/fia-public-release-tools651/node_modules/.bin/vercel --report /tmp/fia-bridge-candidate-checks.json
git push origin HEAD:main
vercel promote https://football-research-qbhk7f5pi-marco12138s-projects.vercel.app --scope marco12138s-projects --timeout 3m
curl -fsS https://football-research-neon.vercel.app/api/football/release-status
```

The deployment commands ran from the isolated manifest export with CLI 65.1.0;
credentials were neither printed nor committed. Rollback remains available at
previous verified deployment `dpl_Evj6xjZvM2P7tzscD9he4n8ujBV7`.

No new scientific run, research-gate change, model fitting or default model
upgrade occurred. PFF publication and broader onboarding changes remain separate.
