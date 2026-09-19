const json = (payload, status = 200) => new Response(JSON.stringify(payload), {
  status,
  headers: { "content-type": "application/json; charset=utf-8" },
});

const authorized = (request, env) => {
  const expected = `Bearer ${env.GATEWAY_TOKEN}`;
  return Boolean(env.GATEWAY_TOKEN) && request.headers.get("authorization") === expected;
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return json({ status: "ok", storage: "cloudflare-r2-d1",
        capabilities: { feedback_read_limit: 1000, immutable_offball_reviews: true } });
    }
    if (!authorized(request, env)) {
      return json({ error: "unauthorized" }, 401);
    }

    const analysisMatch = url.pathname.match(/^\/analyses\/([^/]+)$/);
    if (request.method === "GET" && url.pathname === "/analyses") {
      const limit = Math.min(Math.max(Number(url.searchParams.get("limit") || 50), 1), 200);
      const rows = await env.DB.prepare(
        "SELECT payload FROM analyses ORDER BY updated_at DESC LIMIT ?"
      ).bind(limit).all();
      return json({ analyses: rows.results.map((row) => JSON.parse(row.payload)) });
    }
    if (analysisMatch && request.method === "GET") {
      const row = await env.DB.prepare(
        "SELECT payload FROM analyses WHERE analysis_id = ?"
      ).bind(decodeURIComponent(analysisMatch[1])).first();
      return row ? json(JSON.parse(row.payload)) : json({ error: "not_found" }, 404);
    }
    if (analysisMatch && request.method === "PUT") {
      const analysisId = decodeURIComponent(analysisMatch[1]);
      const payload = await request.json();
      await env.DB.prepare(
        "INSERT INTO analyses (analysis_id, payload, updated_at) VALUES (?, ?, ?) " +
        "ON CONFLICT(analysis_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at"
      ).bind(analysisId, JSON.stringify(payload), new Date().toISOString()).run();
      return json({ stored: true, analysis_id: analysisId });
    }

    const feedbackList = url.pathname.match(/^\/analyses\/([^/]+)\/feedback$/);
    if (feedbackList && request.method === "GET") {
      const analysisId = decodeURIComponent(feedbackList[1]);
      const revision = url.searchParams.get("revision");
      const requestedLimit = Number(url.searchParams.get("limit") || 100);
      if (!Number.isInteger(requestedLimit) || requestedLimit < 1) {
        return json({ error: "invalid_limit" }, 400);
      }
      const limit = Math.min(requestedLimit, 1000);
      const query = revision
        ? env.DB.prepare("SELECT payload FROM feedback WHERE analysis_id = ? AND revision = ? ORDER BY created_at DESC, feedback_id LIMIT ?").bind(analysisId, Number(revision), limit)
        : env.DB.prepare("SELECT payload FROM feedback WHERE analysis_id = ? ORDER BY created_at DESC, feedback_id LIMIT ?").bind(analysisId, limit);
      const rows = await query.all();
      return json({ feedback: rows.results.map((row) => JSON.parse(row.payload)) });
    }
    const feedbackItem = url.pathname.match(/^\/feedback\/([^/]+)$/);
    if (feedbackItem && request.method === "PUT") {
      const feedbackId = decodeURIComponent(feedbackItem[1]);
      const payload = await request.json();
      const immutableReview = Boolean(payload.model_params_json?.offball_review);
      const result = await env.DB.prepare(
        "INSERT INTO feedback (feedback_id, analysis_id, revision, payload, created_at) VALUES (?, ?, ?, ?, ?) " +
        (immutableReview ? "ON CONFLICT(feedback_id) DO NOTHING"
          : "ON CONFLICT(feedback_id) DO UPDATE SET payload=excluded.payload")
      ).bind(
        feedbackId,
        payload.analysis_id,
        Number(payload.revision),
        JSON.stringify(payload),
        payload.created_at || new Date().toISOString(),
      ).run();
      if (immutableReview && result.meta.changes === 0) {
        return json({ error: "review_already_exists" }, 409);
      }
      return json({ stored: true, feedback_id: feedbackId });
    }

    if (request.method === "GET" && url.pathname === "/objects") {
      const prefix = url.searchParams.get("prefix") || "";
      const cursor = url.searchParams.get("cursor") || undefined;
      const listing = await env.ARTIFACTS.list({ prefix, cursor, limit: 1000 });
      return json({
        objects: listing.objects.map((item) => ({ key: item.key, size: item.size, etag: item.etag })),
        truncated: listing.truncated,
        cursor: listing.truncated ? listing.cursor : null,
      });
    }
    if (url.pathname.startsWith("/objects/")) {
      const key = decodeURIComponent(url.pathname.slice("/objects/".length));
      if (!key || key.includes("..")) return json({ error: "invalid_key" }, 400);
      if (request.method === "PUT") {
        await env.ARTIFACTS.put(key, request.body, {
          httpMetadata: { contentType: request.headers.get("content-type") || "application/octet-stream" },
        });
        return json({ stored: true, key });
      }
      if (request.method === "GET") {
        const object = await env.ARTIFACTS.get(key);
        if (!object) return json({ error: "not_found" }, 404);
        const headers = new Headers();
        object.writeHttpMetadata(headers);
        headers.set("etag", object.httpEtag);
        return new Response(object.body, { headers });
      }
      if (request.method === "HEAD") {
        const object = await env.ARTIFACTS.head(key);
        return object ? new Response(null, { status: 200 }) : new Response(null, { status: 404 });
      }
      if (request.method === "DELETE") {
        await env.ARTIFACTS.delete(key);
        return json({ deleted: true, key });
      }
    }
    return json({ error: "not_found" }, 404);
  },
};
