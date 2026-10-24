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
completed GitHub's official device authorization. The check is installed on the
repair branch; its actual run result must be recorded before promotion.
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
