# Coordinate quality publication verification

- Code commit: `e6f8ec23088bebecc81757bf01337caacb2660d5`.
- Deployment: `dpl_BgHi3Ja8aHwDwepE3xWMaf2kj1gy`.
- Exact build: `https://football-research-24x3o6git-marco12138s-projects.vercel.app`.
- Public page: `https://football-research-neon.vercel.app/research/models?chapter=coordinate-quality&lang=zh-CN`.
- The staged production build was tested before promotion; production was then checked anonymously.

## Checks

- Local full suite: 755 passed, one existing Starlette/AnyIO deprecation warning.
- Isolated GitHub source: 692 passed, four intentionally skipped private-excerpt
  tests, the same dependency warning. No private fixtures were copied to make
  the public test run pass. The local working tree contains additional unpublished
  test modules, so these suite sizes are not interchangeable.
- The three existing public pass-network cases retain all 90 frozen comparison
  rows and original frame timestamps. ETag/304 and review-read denial passed.
- All 1,011 prior public data artifacts retained their manifest hashes.
- Chinese and English method pages and downloads return 200. Public PFF page,
  catalog, case API and private file paths return 404, including without login.
- Desktop 1440x1000 and mobile 390x844 were checked. New method content has no
  horizontal overflow; no new browser console errors were observed.
- No human-review submission, private-practice upload or model training occurred.

Only code and functionality/method descriptions were authorized for publication.
Real coordinate audits, excerpts and screenshots remain local. The model digest
remains `6f7359a307f0`; this release does not change tactical model evidence gates.
