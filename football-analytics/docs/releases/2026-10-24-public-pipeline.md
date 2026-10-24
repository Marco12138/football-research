# Public release pipeline repair

## Scope and failure

The Git-triggered build of `fa7d6e2` failed with `LAMBDA_SIZE_EXCEEDED`:
412.79 MiB before optimization and 245.05 MiB afterwards, against the builder's
225 MiB allowance (its logs label MiB as MB). Production remained on the verified `e6f8ec2` release.
This is a packaging failure, not evidence that a research model or test failed.

No model calculation, existing API payload, replay frame, frozen research result or
private working-tree change is altered. Work is performed in an independent checkout.
An additive read-only release receipt endpoint verifies deployment contents.

## One release boundary

`release/public-manifest.json` replaces the sequence of temporary-directory
dependencies for future releases. Its initial inventory is derived only from the
previously verified `20261022-coordinate-quality-code-only-v1` release and its
upload exclusions. Runtime sources, public datasets, bilingual reports and static
PDF/Three.js assets have explicit paths and SHA-256 digests. Existing published
gzip downloads are preserved byte-for-byte, including their container headers.

Both repository and app `.vercelignore` files are generated from the same manifest.
Every directory is denied by default; only named files are re-admitted. No private
directory is scanned to discover additional release inputs. A new approved file
requires a deliberate manifest update and review. Source edits require a new hash.

The export command reads committed Git objects, not the working tree. It rejects
symlinks, path traversal, missing objects and changed hashes. PFF observations,
raw downloads, local databases, personal practice exports and human review records
are excluded. Previously published code implementing local-only PFF routes remains;
this does not authorize publishing PFF observations.

## Size gates

- Approved source budget: 210,000,000 bytes, including static assets.
- Each built Python function: 232,783,872 bytes (222 MiB), including
  dependencies and runtime shims. ZIP size and build cache size are not substitutes.
- Static assets: 30,000,000 bytes, separately hash-checked.

These are project safety budgets, not a universal claim about Vercel plan limits.
The actual platform build must also succeed. Do not remove a feature or frozen
public result merely to pass a budget; investigate and document any required change.

The initial 220,000,000-byte local budget incorrectly treated MiB as MB. Builder
28.0.0 defines its allowance as `225 * 1024 * 1024` and deliberately fills unused
space with dependency bytecode up to `220 * 1024 * 1024`. Thus lossless source
compression makes room for more dependency bytecode rather than necessarily
reducing final function bytes. The corrected 222 MiB project gate preserves
3 MiB below the observed platform allowance and accommodates generated runtime
metadata above its bytecode-fill target. Both source and actual function gates
remain mandatory; no model files are removed to pass them.

## Deployment sequence

Direct Git auto-deployment is disabled in versioned Vercel configuration. The
`Public release checks` workflow is supplied under `.github/workflows/`.
The user explicitly authorized GitHub's workflow permission on 2026-10-24 and
completed GitHub's official device authorization. The check passed on the repair
branch and then on `main` before final acceptance (run links below).
The workflow needs no production secrets and does not
publish data or deploy a website; it exports the same manifest, builds on Linux,
checks actual function bytes, and saves only a small size receipt.

After reviewing and committing a release:

```sh
python football-analytics/scripts/public_release.py stage --ref COMMIT --destination /tmp/fia-release
python football-analytics/scripts/public_release.py init-build --destination /tmp/fia-release
cd /tmp/fia-release
vercel deploy --prod --skip-domain --scope marco12138s-projects
# Run from the reviewed source checkout, against this exact Linux deployment.
python football-analytics/scripts/public_release.py check-live --url DEPLOYMENT_URL
python football-analytics/scripts/verify_public_candidate.py --url DEPLOYMENT_URL --report /tmp/candidate-checks.json
# Test this exact deployment before promotion.
vercel promote DEPLOYMENT_URL --scope marco12138s-projects
```

Use fixed Vercel CLI `65.1.0` and Python `3.12`, matching the verified Linux build.
Project IDs are public metadata; credentials remain
in the existing CLI login or protected environment, never in the manifest, command
arguments or committed files. Runtime environment variables stay on Vercel.
On macOS verify target architecture before deploying any prebuilt native dependency;
Linux is authoritative; a macOS build with incompatible native wheels must not be
deployed. The Ubuntu workflow independently runs `vercel build` and `check-output`.
The source deployment is built on Vercel's Linux infrastructure and must also pass
`check-live` before promotion. A prepared workflow is not a passed CI run.

Standalone builder 28 defaults to manylinux_2_17, even on a newer Ubuntu runner.
This incorrectly force-bundled modern compatible wheels in the first two CI runs.
The CI-only build explicitly uses the runner's detected Linux libc through
`VERCEL_BUILD_IMAGE=ubuntu-ci-audit` and supplies the builder's Python discovery
path. This is not Vercel's Amazon Linux image and CI output must not be deployed.
Production is always built remotely and its exact immutable function is checked
again. No account credentials or production environment files enter CI.

The CI build also sets `VERCEL_PYTHON_COMPILEALL=1`, matching the tested remote
candidate's bytecode-first packing. Without it, builder 28 fills whole packages
up to its 225 MiB knapsack ceiling, exceeding this project's stricter 222 MiB
gate. This setting changes packing, not model calculations or source inventory;
the budget is not relaxed. Directory and file size diagnostics are emitted before
the gate so future packing differences remain visible.

## Lossless replay packaging

Only previously approved public Metrica defensive replay JSON files are packaged
as deterministic gzip. All original JSON files remain unchanged in Git. The
manifest records each original digest, byte length and compressed path; verification
decompresses every file and checks exact equality. The API prefers original JSON
locally and reads gzip when only the public package is present. No sampling,
rounding, removed frames, changed values or private-record discovery is involved.

## Verification and rollback

Test full committed-source regression, staged-source import and representative
Chinese/English pages, reports, replay controls, 15/20 m reception networks and
private-route rejection. Confirm the production version after promotion. No test
human opinions may be written to a real review store. Preserve the previous
production deployment for rollback. Update the release receipt with actual results;
this document alone does not claim that build or publication succeeded.

## Not changed

No new research fitting, data migration, PFF upload, practice-history synchronization,
review-data publication, dependency-removal shortcut or destructive workspace cleanup.

## Acceptance record, 2026-10-24

The exact staged production candidate was promoted, without rebuilding, to
https://football-research-neon.vercel.app. Deployment:
`dpl_Evj6xjZvM2P7tzscD9he4n8ujBV7`, runtime source commit
`94150b43ea0ccfb3850f60bef113075c51faf0d3`. Later commits only change CI,
this report and the external smoke verifier, none of which changes the approved
runtime inventory. Main was fast-forwarded without force to `2753c4f` before
this documentation update. The original working directory was not updated or reset.

| Check | Observed result |
| --- | --- |
| Approved upload | 1,220 files; 149,986,775 bytes including static assets |
| Source manifest SHA-256 | `9af616d079b736d2c39785425d6684a54860b2070ed6f110724591018eb53a60` |
| Remote immutable function | 230,688,086 bytes; passes 232,783,872-byte project gate |
| Remote gate headroom | 2,095,786 bytes; additional content still requires a new size check |
| CI Linux function | 230,687,842 bytes; independently passes the same gate |
| CI static assets | 18,871,435 bytes |
| Runtime asset integrity | 1,172/1,172 approved application files verified; zero missing, changed or unexpected files |
| Runtime privacy | Zero private-file detections or external symlinks |
| Regression suite | 726 collected; 722 passed; 4 skipped; 0 failed/errors |
| Candidate smoke tests | 34 read-only HTTP checks passed; zero opinion/practice writes |

The four skips are the private native PFF excerpt cases in `test_pff_network.py`.
Those observations are deliberately absent from the public checkout; this is not
a claim that the private-data tests ran. One existing Starlette/AnyIO deprecation
warning remains. No scientific evaluation or frozen success gate was rerun.

CI evidence: [repair branch](https://github.com/Marco12138/football-research/actions/runs/40122063935)
and [main](https://github.com/Marco12138/football-research/actions/runs/40122197106), both successful.
Earlier failed attempts remain visible: manylinux wheel compatibility, the
initial decimal-byte budget, and the CI default knapsack packing were diagnosed;
no failed history or test was removed to manufacture a passing result.

Executed from the isolated checkout (tools resolve to pinned local executables):

```sh
python -m pytest tests -q --junitxml=/tmp/fia-public-release-final-regression.xml
python football-analytics/scripts/verify_public_candidate.py --url https://football-research-i2b9voq6s-marco12138s-projects.vercel.app --report /tmp/fia-public-candidate-final-checks.json
git push origin HEAD:main
vercel promote dpl_Evj6xjZvM2P7tzscD9he4n8ujBV7 --scope marco12138s-projects --timeout 3m
curl --fail-with-body https://football-research-neon.vercel.app/api/football/release-status
vercel inspect football-research-neon.vercel.app --scope marco12138s-projects
vercel logs --deployment dpl_Evj6xjZvM2P7tzscD9he4n8ujBV7 --query 'level:error' --since 30m --limit 20 --json --scope marco12138s-projects
```

The live domain resolves to the tested deployment and returns the exact manifest
receipt. Unauthenticated health, English home, Chinese datasets, English game
and English PDF requests returned HTTP 200. Candidate checks also cover all three
Metrica analysis manifests and actual first frame chunks, team-style APIs,
player-view, decision-game, Chinese/English Markdown and PDF hash verification.
The PFF-local endpoint returns 404; the pressing-review endpoint returns 403.

Browser verification used case `5ad41431ee0760790fb6`. The public replay retains
126 native frames: at the anchor, 15 m shows 1 direct receiver, 3 second-hop
receivers and 1 visible bridge; 20 m shows 3, 5 and 0 respectively. Stepping
850.68 to 850.72 seconds updates the observed geometry. Playback was also tested
locally in a serverless-mode isolated store, without recording human opinions.
Desktop 1280 px and mobile 390 px have no horizontal overflow; the canvas,
controls and boundary text render, and no browser console errors were captured.
The new deployment's bounded runtime error query returned zero records for
18:17:02-18:47:02 UTC; this is a time-bounded check, not continuous monitoring.

Rollback target remains `dpl_BgHi3Ja8aHwDwepE3xWMaf2kj1gy` (`e6f8ec2`).
Historical failed commit checks remain historical; subsequent pushes now run the
whitelist/size workflow instead of automatically publishing the entire repository.
