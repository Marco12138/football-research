# Coordinate quality: code and methods release

## Scope

Public scope is code and bilingual methodology only. Authorization to publish
the external PFF observations has not been confirmed. No coordinates, excerpts,
private audit results, practice history or human reviews are included.

The public entry is `/research/models?chapter=coordinate-quality`. It explains
record cadence versus distinct-coordinate cadence, conservative anomaly gates,
visibility transitions and radius-threshold edge changes. Existing public
replays and previously published artifacts remain unchanged.

## Implementation

- `coordinate_cadence.py` tracks distinct updates per identity and channel using
  history only. A repeated coordinate is a held value, not proof of standing still.
- Rate normalization needs three previous consistent update cycles. Unknown
  cadence remains conservative; no coordinates are smoothed or fabricated.
- A suspected coordinate jump suppresses only the affected entity's geometry
  until two valid updates, rather than blanking the entire network. A suspect
  root or invalid clock can still make a local network unavailable.
- Edge changes report data-quality, identity/visibility, distance-threshold and
  two-hop membership causes separately. Geometric proximity is not a blocked pass.
- Raw and provider-smoothed layers remain separate. Smoothing cannot silently
  erase a raw-coordinate warning. Neither layer is asserted to be noise-free truth.

## Privacy controls

The local replay requires explicit opt-in, a loopback client and host, no proxy
headers, and non-serverless execution. Public PFF routes fail closed with 404.
Private responses use `private, no-store`; no review-write endpoint is added.
The release builder rejects `outputs/pff_local_audit`, databases, raw downloads,
credentials and private practice exports. Existing public artifacts are hash-checked.

## Verification

Automated checks cover causal invariance, held-value cadence, genuine large-update
suspicions, local graph isolation, raw/smoothed gates, exact source preservation,
threshold versus visibility causes, full-pitch bounds and public-access denial.
Real-data audits and browser screenshots remain local; they are not distribution fixtures.

No training, tactical-success labels, optimal-pass claims or automatic human
judgements are introduced. Remaining uncertainties include vendor sampling and
smoothing semantics, camera acquisition timing, and independent video validation.
