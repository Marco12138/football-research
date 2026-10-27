"""Read-only candidate smoke checks, authenticated with an existing Vercel login."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from public_release import check_live


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--vercel", default="vercel")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    receipt = check_live(args.url, args.vercel, root)
    rows = []

    def get(path, expected=200):
        output = subprocess.check_output([args.vercel, "curl", args.url.rstrip("/") + path,
            "--scope", "marco12138s-projects", "--", "-sS", "-L", "--max-time", "90", "-w", "\n%{http_code}"])
        body, status = output.rsplit(b"\n", 1)
        rows.append({"path": path, "status": int(status), "bytes": len(body),
                     "passed": int(status) == expected})
        if int(status) != expected:
            raise RuntimeError(f"Unexpected HTTP {status.decode()} for {path}")
        print(f"PASS {status.decode()} {path}", flush=True)
        return body

    for path in ["/health", "/?lang=zh-CN", "/?lang=en", "/datasets?lang=en",
                 "/research/marking-network?lang=zh-CN", "/research/models?lang=en", "/research/team-style?lang=zh-CN",
                 "/research/pressing-lab?lang=zh-CN", "/research/player-view?lang=en", "/research/decision-game?lang=zh-CN"]:
        get(path)
    for path in ["/api/football/research/player-view", "/api/football/research/decision-game",
                 "/api/football/research/team-style/continuity", "/api/football/research/team-style/season-peers"]:
        json.loads(get(path))
    for analysis_id in ("261d970b-f5f5-4c1d-9f59-e0bcc9365c58", "4d91e44e-9e3e-411d-a9cb-238c1498fc1e",
                        "e352ad30-2657-4b45-bce0-1a29d8ff49fb"):
        get(f"/analyses/{analysis_id}?lang=zh-CN")
        metadata = json.loads(get(f"/api/football/analyses/{analysis_id}/defensive-interaction/manifest"))
        assert metadata["frame_count"] > 0
        first_chunk = metadata["chunks"][0]
        assert first_chunk["url"].startswith(f"/api/football/analyses/{analysis_id}/defensive-interaction/chunks/")
        replay = json.loads(get(first_chunk["url"]))
        assert len(replay["frames"]) == first_chunk["frame_count"]
        assert all(frame["players"] for frame in replay["frames"])
    get("/api/football/research/pff-local", 404)
    get("/research/pff-local?lang=zh-CN", 404)
    for endpoint in ("dynamics", "pass-audit", "space"):
        get(f"/api/football/research/pff-local/cases/pff-3819-6/{endpoint}", 404)
    for lang in ("zh-CN", "en"):
        page = get(f"/research/models?chapter=bridge-scope&lang={lang}")
        assert f"/static/docs/bridge-scope.{lang}.md".encode() in page
        methods = get(f"/static/docs/bridge-scope.{lang}.md")
        assert b"0-1-2-3-4-5-6-0" in methods
    catalog = json.loads(get("/api/football/research/pressing-lab"))
    assert catalog["publication"]["review_storage"] == "not_published"
    case_id = "5ad41431ee0760790fb6"
    base = f"/api/football/research/pressing-lab/{catalog['run_id']}/cases/{case_id}"
    origin = json.loads(get(base + "/origin"))
    judgment = origin["packet_sha256"]
    # Published machine judgments are immutable. No POST, opinion or practice write is made.
    query = f"?judgment_id={judgment}"
    json.loads(get(base + "/outcome" + query))
    chunk = json.loads(get(base + "/reception-network" + query + "&start=0&limit=25"))
    assert chunk["frames"]
    for frame in chunk["frames"]:
        if frame.get("status") == "ok":
            for radius in ("15", "20"):
                scopes = frame["networks"][radius]["bridge_scopes"]
                assert set(scopes["displayed_full_bridge_ids"]) <= set(scopes["local_bridge_ids"])
                assert set(scopes["local_only_bridge_ids"]).isdisjoint(scopes["full_bridge_ids"])
                assert not scopes["is_complete_team_truth"]
    get(base + "/reviews" + query + "&reviewer_id=release-read-only-check", 403)
    reports = json.loads(get("/api/football/research/reports"))["reports"]
    sample = next(r for r in reports if r["id"] == "wide-pressure")
    for lang in ("zh-CN", "en"):
        get(sample["downloads"][lang])
        pdf = get(sample["pdf_downloads"][lang])
        assert pdf.startswith(b"%PDF-")
        assert hashlib.sha256(pdf).hexdigest() == sample["pdf_metadata"][lang]["sha256"]
    args.report.write_text(json.dumps({"candidate": args.url, "release": receipt, "checks": rows,
        "writes": 0, "status": "passed"}, indent=2) + "\n")


if __name__ == "__main__":
    main()
