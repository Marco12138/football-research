# Phase 1 Architecture Review

## Existing workspace

The parent repository contains four Python research codebases and no existing Web application, user system, database, file-upload workflow, or task queue.

Reusable research logic:

- `football_data_mvp`: StatsBomb event and pinned 360 loading, coordinate cleaning, basic metrics, and event-time position validation.
- `football_flow_disturbance`: pitch grids, Gaussian influence, pressure fields, pass-lane metrics, and report concepts.
- `football_spatial_threat`: match metadata, lineup downloads, data validation, and football plotting.
- Root crossing project: provider normalization, configurable zones, model reporting, and Chinese research outputs.

## Architecture decision

The platform is an independently runnable application inside the parent repository:

- Pure package: `analytics/football_analytics`
- API and persistence: `backend/app`
- Server-rendered frontend: `frontend`
- Runtime data: `var`, excluded from Git

Existing research packages are not imported at runtime. Selected ideas are reimplemented behind one stable schema to avoid the workspace's multiple `src` packages and import-shadowing risk.

## Technology decision

- FastAPI, Pydantic, SQLAlchemy, SQLite
- Jinja2, vanilla JavaScript, CSS
- pandas, NumPy, matplotlib
- No Node.js, login system, Celery, PDF, deep learning, xT, or VAEP in v1

## Data boundary

The sample match uses the StatsBomb Open Data commit `533862946a73`. Events and 360 data from current `master` must not be mixed because their event UUIDs do not overlap for match `3895158`.

StatsBomb 360 is treated as event-time freeze-frame data, not continuous tracking. Speed and direction model controls remain inactive when those observations are absent.
