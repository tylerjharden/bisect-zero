export async function handleRequest(request, env) {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/{2,}/g, "/").replace(/\/+$/, "") || "/";
  if (path === "/api/analyze") {
    if (request.method !== "POST") {
      return json({ error: "method_not_allowed" }, 405);
    }
    let body;
    try {
      body = await request.json();
    } catch {
      return json({ error: "invalid_json" }, 400);
    }
    if (body === null || typeof body !== "object" || Array.isArray(body) || typeof body.case_id !== "string" || body.case_id.trim() === "") {
      return json({ error: "case_id_required" }, 400);
    }
    return json({ schema_version: 1, case_id: body.case_id.trim(), status: "accepted" }, 200);
  }
  if (!env || !env.ASSETS || typeof env.ASSETS.fetch !== "function") {
    return json({ error: "assets_unavailable" }, 500);
  }
  return env.ASSETS.fetch(request);
}

function json(payload, status) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

export default {
  fetch(request, env) {
    return handleRequest(request, env);
  },
};
