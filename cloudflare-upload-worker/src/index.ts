interface Env {
  IMAGES_BUCKET: R2Bucket;
  UPLOAD_API_KEY: string;
  UPLOAD_PREFIX?: string;
  PUBLIC_BASE_URL?: string;
  MAX_UPLOAD_BYTES?: string;
}

const corsHeaders = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET,HEAD,POST,OPTIONS",
  "access-control-allow-headers": "Content-Type,X-Upload-Key",
  "access-control-max-age": "86400",
};

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { headers: corsHeaders });
    }

    if (request.method === "GET" && url.pathname === "/") {
      return json(
        {
          service: "ecommerce-main-image-upload-gateway",
          upload: "POST /upload?key=<object-key>",
          files: "GET /files/<object-key>",
          health: "GET /healthz",
        },
        200,
      );
    }

    if (request.method === "GET" && url.pathname === "/healthz") {
      return json({ ok: true, timestamp: new Date().toISOString() }, 200);
    }

    if (request.method === "POST" && url.pathname === "/upload") {
      return handleUpload(request, env, url);
    }

    if ((request.method === "GET" || request.method === "HEAD") && url.pathname.startsWith("/files/")) {
      return handleGetFile(request, env, url);
    }

    return json({ error: "Not found" }, 404);
  },
};

async function handleUpload(request: Request, env: Env, url: URL): Promise<Response> {
  const expectedKey = env.UPLOAD_API_KEY?.trim();
  const providedKey = request.headers.get("x-upload-key")?.trim() ?? "";
  if (!expectedKey || providedKey !== expectedKey) {
    return json({ error: "Unauthorized" }, 401);
  }

  const contentLength = Number.parseInt(request.headers.get("content-length") ?? "0", 10);
  const maxUploadBytes = Number.parseInt(env.MAX_UPLOAD_BYTES ?? "15728640", 10);
  if (Number.isFinite(contentLength) && contentLength > maxUploadBytes) {
    return json({ error: "Payload too large", maxUploadBytes }, 413);
  }

  const contentType = request.headers.get("content-type") || "application/octet-stream";
  const key = normalizeKey(url.searchParams.get("key"), env.UPLOAD_PREFIX, contentType);
  if (!key) {
    return json({ error: "Invalid object key" }, 400);
  }
  if (!request.body) {
    return json({ error: "Missing request body" }, 400);
  }

  const object = await env.IMAGES_BUCKET.put(key, request.body, {
    httpMetadata: {
      contentType,
      cacheControl: "public, max-age=31536000, immutable",
    },
    customMetadata: {
      uploadedAt: new Date().toISOString(),
      source: "ecommerce-main-image-worker",
    },
  });

  return json(
    {
      success: true,
      key,
      size: object?.size ?? contentLength,
      url: buildPublicUrl(url, env, key),
      contentType,
    },
    200,
  );
}

async function handleGetFile(request: Request, env: Env, url: URL): Promise<Response> {
  const key = url.pathname.replace(/^\/files\//, "");
  if (!key) {
    return json({ error: "Missing key" }, 400);
  }

  const object = await env.IMAGES_BUCKET.get(key);
  if (!object) {
    return json({ error: "File not found" }, 404);
  }

  const headers = new Headers(corsHeaders);
  object.writeHttpMetadata(headers);
  headers.set("etag", object.httpEtag);
  headers.set("cache-control", "public, max-age=31536000, immutable");

  if (request.method === "HEAD") {
    return new Response(null, { status: 200, headers });
  }

  return new Response(object.body, { status: 200, headers });
}

function normalizeKey(rawKey: string | null, prefix: string | undefined, contentType: string): string | null {
  const cleanPrefix = (prefix ?? "ecommerce-images").trim().replace(/^\/+|\/+$/g, "");
  let key = (rawKey ?? "").trim().replace(/^\/+/, "");

  if (!key) {
    const extension = extensionFromContentType(contentType);
    key = `${cleanPrefix}/uploads/${new Date().toISOString().slice(0, 10)}/${crypto.randomUUID()}${extension}`;
  } else if (cleanPrefix && !key.startsWith(`${cleanPrefix}/`)) {
    key = `${cleanPrefix}/${key}`;
  }

  if (key.includes("..") || key.startsWith("/")) {
    return null;
  }

  return key
    .split("/")
    .filter(Boolean)
    .map((segment) => segment.replace(/[^A-Za-z0-9._-]/g, "-"))
    .join("/");
}

function extensionFromContentType(contentType: string): string {
  if (contentType.includes("jpeg")) return ".jpg";
  if (contentType.includes("png")) return ".png";
  if (contentType.includes("webp")) return ".webp";
  if (contentType.includes("gif")) return ".gif";
  return ".bin";
}

function buildPublicUrl(url: URL, env: Env, key: string): string {
  const base = (env.PUBLIC_BASE_URL || url.origin).replace(/\/+$/, "");
  return `${base}/files/${encodePath(key)}`;
}

function encodePath(value: string): string {
  return value
    .split("/")
    .map((segment) => encodeURIComponent(segment))
    .join("/");
}

function json(payload: unknown, status: number): Response {
  return new Response(JSON.stringify(payload, null, 2), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      ...corsHeaders,
    },
  });
}
