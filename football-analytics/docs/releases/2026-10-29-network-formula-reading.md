# Formula-to-frame readings for reception networks

## 0. Summary

Release `20261029-network-formula-reading-v1` connects existing network formulas
to the same native replay frame, selected connection and 15/20 m setting.
This is a bilingual presentation change, not a new scientific evaluation.

## 1. Mathematics

No model or parameter changed. The display transcribes existing definitions:

\[
\{i,j\}\in E_L\iff i\ne j,\quad\|x_i-x_j\|\le L,
\qquad V_2=\{i:d_G(s,i)\le2\}.
\]

Here positions and L are in metres; s is the original carrier and graph distance
counts hops, not seconds or recorded passes. Only teammate positions define the
unfiltered reception edges. The induced two-hop graph is G[V2].

\[
e\in B(G)\iff c(G-e)>c(G),\qquad e\in E.
\]

The component count c is evaluated separately for the full eligible graph and
its two-hop induced subgraph. An excluded or absent edge is not classified as
a non-bridge. A fixed partition's crossing count is not a minimum cut.

\[
u_0={(d-a)\cdot(b-a)\over\|b-a\|^2},\quad
u=\min(1,\max(0,u_0)),\quad q=a+u(b-a),\quad
c_{\rm lane}=\min_{d\in D}\|d-q_d\|.
\]

The clamped, endpoint-inclusive clearance is in metres. The cyan segment uses
the packet's ball-to-receiver endpoints for eligible direct outlets and player
centres for other edges. Missing ball eligibility is not replaced by a different
segment. This does not change the published interior-only exclusion rule.
No parameters were fitted, and identifiability diagnostics are not applicable.

## 2. Data

The three existing public Metrica counterexamples remain unchanged:

| Case | Match | Native onset | Purpose |
| --- | --- | --- | --- |
| `81f26dd0c73b35ecfbf8` | sample-game-2 | 570.12 s | Endpoint pressure versus lane-interior proximity |
| `5ad41431ee0760790fb6` | sample-game-3 | 850.68 s | Same edge under 15/20 m graph rules |
| `1b40e8895a7d08f3e750` | sample-game-2 | 3841.40 s | Direct/second-hop outlets and retained label ambiguity |

These are previously inspected explanation cases, not training or new held-out
validation. The second case's existing A19-A18 edge is a bridge at 15 m but not
20 m; its approximately 0.72 m ball-line clearance is nearest at the start end.
Those readings establish neither successful blocking nor a best pass.
Anonymous match-local identity, metric coordinates, native timestamps, eligible
player counts, input version and hash remain traceable. Provider smoothing is
unknown and there is no synchronized video. No new data was selected or uploaded.

## 3. Architecture

- `frontend/static/js/network-reading.js:1`: read-only adapter, three bilingual
  definitions, same-frame readings and selected-segment measurement overlay.
- `frontend/templates/network_reading.html:1`: concept switches, data/animation/
  limitations, optional standard notation, symbols and provenance.
- `frontend/static/css/network-reading.css:1`: responsive unframed layout.
- `frontend/static/js/pressing-lab.js:125`: existing timeline and edge selection
  feed the adapter; no second timeline or network request layer. Case changes
  clear the explanation, and unavailable frames do not retain stale values.
- `frontend/templates/network_example_links.html:1`: links from concept chapters
  and the passing-network research page to the three retained examples.
- `frontend/templates/pressing_lab.html:50`, `model_guide.html:32`, and
  `passing_network.html:21`: existing-page integration, not new routes.
- `tests/network_reading.test.cjs:1` and `tests/test_network_reading.py:1`:
  display contracts, strict typesetting, privacy and real-case parity checks.
- `release/public-manifest.json:1` and generated root/app upload rules:
  individually approved presentation assets only.

No API, schema, analytics, backend, task state or review-storage change. Original
reports, frozen outputs, downloads, counterexamples and degenerate-cut results
are retained. The display does not use actual future receivers to change current
geometry or archived origin judgments.

## 4. Verification

This is not a new preregistered experiment or a claim of improvement over a
baseline. Acceptance is parity with existing packets, correct scope/segment
labels, bilingual responsive rendering and no private-data publication.

Commands run from the app root:

```sh
env PYTHONPATH=/tmp/fia-bridge-scope-deps:/tmp/fia-event-geometry-deps NODE_BINARY=/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m pytest -ra --junitxml=/tmp/fia-network-reading-tests.xml
python3 scripts/public_release.py rules
git diff --check
```

Full suite: 802 passed, 13 private-fixture skips, one pre-existing AnyIO warning.
The six added pytest cases include ten JavaScript contract checks and checks
against every selected edge at both radii in all three retained origin packets.
The first full run caught the expected stale release allowlist hashes; after
explicitly reviewing/updating the eight presentation assets, the full run passed.

Local browser QA used port 8066 with an isolated temporary read-only runtime;
8012/8021 and private review databases were untouched. Checks covered three
cases, 15/20 m, concept/edge selection, next-frame synchronization, three existing
partition rules, original replay return, Chinese/English, optional MathML and
concept-to-case links at desktop 1440x1000 and mobile 390x844. No page-width
overflow or application console error was observed. Long formulas scroll within
their own focusable container. No human review was submitted.

## 5. Not done

- No training, new prediction, parameter change, accuracy claim or gate upgrade.
- No inferred pass feasibility, defensive success, intent or best-pass ranking.
- No replacement of old interior-only lane rules with endpoint clearance.
- No rewriting of historical reports, frozen results or anonymous identities.
- No PFF observation, personal practice, opinion or database publication.
- This connects three concepts and three existing examples; it does not claim
  that all historical research formulas now have interactive examples.

## 6. Next

Use the three retained cases for human discussion of endpoint pressure, internal
lane proximity and graph scope. Any future scientific comparison or new source
requires a separate protocol; clearer rendering does not validate the model.

## 7. Publication

Published release: `20261029-network-formula-reading-v1`.

- Runtime commit: `2452fbde0f908ab3028cbe1fbfbe5f1090fb80ce`, pushed to
  `codex/public-release-presentation` and `main` in
  `Marco12138/football-research`.
- GitHub checks: runs `40936214131` and `40936214279` succeeded.
- Manifest SHA-256:
  `8f729ec794d99c45fc0310ac08191b70c7ae295d06a36ad303f1d61b05180b36`.
- Candidate deployment: `dpl_EysPKwXeTqhbH83nFjjrKjQGUHUE`,
  `https://football-research-b5n2w53i4-marco12138s-projects.vercel.app`.
- Promoted that exact verified build, without rebuilding, to
  `https://football-research-neon.vercel.app`.
- Rollback deployment: `dpl_4T3C8fR3CHhzcRxNpHtQymSopBTw`.

The isolated stage contained 1,239 allowlisted source files, totaling
150,459,334 bytes. Runtime verification checked 1,189 approved files: zero
missing, changed, unexpected or private files, and zero external symlinks.
The function package was 230,687,308 bytes against the 232,783,872-byte release
budget (2,096,564 bytes remaining). No private databases or PFF source data were
staged. A broken temporary CLI installation was replaced by a separate temporary
installation of the same pinned Vercel CLI 65.1.0; project dependencies were not
changed.

All 42 candidate smoke checks passed, including existing replay/chunk endpoints,
player-view and decision-game catalogues, bilingual Markdown/PDF downloads,
five unavailable PFF paths returning 404, and private-review reads returning
403. Candidate browser checks covered Chinese desktop and English mobile before
promotion. Production release metadata matched the verified manifest and
runtime audit after promotion.

Production browser verification repeated the second retained case in Chinese
at 1440x1000 and English at 390x844: archived machine judgment/reveal, same-frame
15/20 m bridge contrast, lane readout, expandable MathML and evidence boundaries.
At 850.68 s, the selected A19-A18 edge was a bridge at 15 m but not at 20 m;
the nearest opponent H9 was 0.72 m from the ball-to-receiver segment, at its
start endpoint. These are existing-packet display checks, not new evidence of
defensive success. No page-width overflow or browser warning/error was observed.
No human opinion or practice record was submitted.

The bounded production error-log check returned zero records for
2026-10-29 18:55:45-19:05:45 UTC; this is an observation window, not a guarantee
about later traffic. Desktop and mobile screenshots were retained locally as
`/tmp/fia-network-reading-public-desktop.png` and
`/tmp/fia-network-reading-public-mobile-en.png`. This receipt is a documentation-only
follow-up; the deployed runtime remains the commit identified above.
