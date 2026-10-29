# Pass-formula reading release receipt

## Release

- Production: <https://football-research-neon.vercel.app>
- Runtime commit: `1f83627317247ba193406c101b228cdb1cef36b0`
- Release ID: `20261029-pass-formula-reading-v1`
- Manifest SHA256: `036676e1f9de11be9e49f9f4afd8b2c8fd3b1cffa545c926e8aa5d0579227ff9`
- Exact deployment: `dpl_CYzYty6YoAB8vCV4wEGfmAJYsZ8Q`
- Candidate: <https://football-research-98rx1cjbt-marco12138s-projects.vercel.app>
- Target/status/framework: production / READY / FastAPI + Jinja2 + native JavaScript.
- Remote build duration:49 seconds. Staged with `--prod --skip-domain`, verified, then promoted without rebuilding.
- GitHub `main` and `codex/public-release-presentation` received the runtime commit through non-force fast-forward pushes. This receipt is documentation-only and does not require redeployment.

## Verification

- Full tests:807 passed,13 skipped because private PFF fixtures are absent,1 existing AnyIO deprecation warning.
- Local and candidate APIs each checked90 configuration/rule rows against current calculation, archived numerical results and the previous production runtime. Production checked the same90 rows against current calculation and archived values.
- Candidate baseline runtime equality passed. `baseline_runtime_parity: false` in the production receipt means the optional old-baseline request was not performed again after promotion, not a failed equality check.
- Historical20261021 implementation fingerprint differs after the earlier bridge-scope revision; all fields other than that explicitly recorded fingerprint match. No frozen files were rewritten.
-42 candidate smoke checks passed, covering existing pages, defensive replay chunks, report Markdown/PDF, public data reads and privacy guards.
- Runtime audit:1191 approved application files verified;0 missing/changed/unexpected application files,0 private files,0 external symlinks. Function bundle230,688,725 bytes within232,783,872-byte budget; runtime-downloaded dependencies are explicitly outside this measurement.
- Both languages checked on desktop1440×1000 and mobile390×844. Local all-three-case interaction checks; candidate and production second-case full flow; production third-case five-hop counterexample. Original playback, two grouping modes,15/20m lengths, three lane rules, selected path, equation disclosures and pre-pass jump remain functional.
- No new browser errors/warnings. Page has no horizontal overflow; long math scrolls inside its own container. Saved production screenshots accompany this receipt.
- Candidate proxy initially mishandled empty304 bodies; corrected the temporary QA proxy and reran the exact cache check successfully. No application code change was involved.
- Runtime error scan on this exact deployment returned0 records for20:10:31–20:15:31UTC. A one-hour request exceeded Hobby retention and was not treated as a clean scan. Longer monitoring/drains were not audited.

## Privacy and limits

- PFF page/API probes returned404. Private review reads returned403; private file paths returned404.
- No human opinions or practice records submitted. Public lock calls only retrieved immutable, already published machine records.
- No model, API schema, training, scientific gate, frozen artifact, source clip or user's other checkout changed.
- No specific minimum-cut edge set is newly rendered. The pair's cut count is not the displayed circle's crossing count; actual-edge membership in every minimum cut remains untested.
- Static reachability is not pass feasibility. No best-pass claim or new prediction-accuracy estimate.

## Commands

```sh
python3 -m pytest tests -ra
python3 tests/verify_pass_formula_public.py http://127.0.0.1:8068 /tmp/fia-pass-formula-local-api.json --baseline https://football-research-neon.vercel.app
python3 scripts/public_release.py rules
python3 scripts/public_release.py stage --destination /tmp/fia-pass-formula-release-20261029 --ref HEAD
python3 scripts/public_release.py init-build --destination /tmp/fia-pass-formula-release-20261029
vercel deploy --prod --skip-domain --scope marco12138s-projects --yes
python3 scripts/public_release.py check-live --url https://football-research-98rx1cjbt-marco12138s-projects.vercel.app --vercel /tmp/fia-network-release-tools/node_modules/.bin/vercel
python3 tests/verify_pass_formula_public.py http://127.0.0.1:8069 /tmp/fia-pass-formula-candidate-api.json --baseline https://football-research-neon.vercel.app
vercel promote https://football-research-98rx1cjbt-marco12138s-projects.vercel.app --scope marco12138s-projects --yes
python3 tests/verify_pass_formula_public.py https://football-research-neon.vercel.app /tmp/fia-pass-formula-production-api.json
vercel logs --deployment dpl_CYzYty6YoAB8vCV4wEGfmAJYsZ8Q --query 'level:error' --since 5m --scope marco12138s-projects --json
```

Local QA used an isolated public-mode fixture on8068 and an authenticated read-only candidate proxy on8069. Existing8012/8021 services were not interrupted. PFF and personal data remain outside both release payloads and this receipt.
