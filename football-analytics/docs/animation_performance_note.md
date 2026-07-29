# Animation Transport Check

Date: 2026-07-30
Environment: local FastAPI development server, Python 3.13, loopback HTTP

## Reproducible case

The check used the pinned StatsBomb match `3895158`, revision `533862946a73`,
with the default 200 event-snapshot sample. It compared the retained legacy
complete-animation endpoint with the new manifest and first chunk.

| Artifact | Measured size |
| --- | ---: |
| Legacy complete animation JSON | 3,613,620 bytes |
| Event-snapshot manifest | 3,736 bytes |
| First 20-frame JSON chunk | 434,316 bytes |
| First chunk with HTTP gzip | 108,675 bytes |
| Gzip / uncompressed chunk | 25.0% |

The manifest described 10 chunks. This means the browser no longer needs the
entire 3.61 MB payload before showing the first frame. It loads the current
chunk, prefetches the next, and holds at most three chunks in memory.

The small continuous-tracking interface fixture produced:

| Item | Result |
| --- | ---: |
| Observed frames | 6 |
| Estimated frame rate | 25 fps |
| Interpolated frames | 0 |
| Manifest | 3,644 bytes |
| Single 6-frame chunk | 124,010 bytes |
| Scalar grid | 30 x 20 |
| Vector grid | 30 x 20 |

## Interpretation

These numbers validate the transport design, not full-match tracking
scalability. The continuous fixture has only four players and the ball. A future
benchmark must use a legitimate 22-player tracking segment and report:

- initial manifest time;
- first-frame time;
- compressed bytes per second of tracking;
- browser memory with three cached chunks;
- render time for positions, scalar, vector, and overlay modes;
- dropped frames at 0.5x, 1x, 2x, and 4x playback.

Binary arrays and Web Workers remain deferred until that benchmark identifies a
measured bottleneck.
