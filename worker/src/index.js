import { isPushServiceEndpoint, sendPushNotification, topicFromString } from "@mmmike/web-push/send";

const TTL_SECONDS = 30 * 24 * 60 * 60;
const TTL_MILLISECONDS = TTL_SECONDS * 1000;
const MAX_BODY_BYTES = 64 * 1024;
const MAX_SCHEDULES = 3000;
const MAX_FUTURE_MILLISECONDS = TTL_MILLISECONDS;
const MAX_PUSH_LATENESS = 2 * 60 * 1000;
const KV_PREFIX = "subscription:";

class RequestError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function headersFor(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    "Cache-Control": "no-store",
    "Vary": "Origin",
  };
}

function reply(body, status, origin) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...headersFor(origin), "Content-Type": "application/json; charset=utf-8" },
  });
}

async function readJson(request) {
  if (!request.body) throw new RequestError(400, "Corpo JSON obrigatório.");
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY_BYTES) {
      await reader.cancel();
      throw new RequestError(413, "Corpo da solicitação muito grande.");
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  try {
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    throw new RequestError(400, "JSON inválido.");
  }
}

function onlyKeys(object, allowed) {
  return object && typeof object === "object" && !Array.isArray(object)
    && Object.keys(object).every(key => allowed.includes(key));
}

function validateSubscription(value) {
  let endpoint;
  try { endpoint = new URL(value?.endpoint); } catch { endpoint = null; }
  if (!onlyKeys(value, ["endpoint", "expirationTime", "keys"])
      || typeof value.endpoint !== "string"
      || value.endpoint.length > 2048
      || !endpoint || endpoint.username || endpoint.password || endpoint.hash
      || !onlyKeys(value.keys, ["auth", "p256dh"])
      || typeof value.keys.auth !== "string"
      || typeof value.keys.p256dh !== "string"
      || value.keys.auth.length > 256
      || value.keys.p256dh.length > 256
      || !isPushServiceEndpoint(value.endpoint)) {
    throw new RequestError(400, "Inscrição de notificações inválida.");
  }
  return {
    endpoint: value.endpoint,
    keys: { auth: value.keys.auth, p256dh: value.keys.p256dh },
  };
}

function validateTimes(value, now) {
  if (!Array.isArray(value) || value.length > MAX_SCHEDULES) {
    throw new RequestError(400, "Agenda de horários inválida.");
  }
  const times = new Set();
  for (const time of value) {
    if (!Number.isSafeInteger(time) || time <= now || time > now + MAX_FUTURE_MILLISECONDS) {
      throw new RequestError(400, "A agenda aceita somente horários futuros dos próximos 30 dias.");
    }
    times.add(time);
  }
  return [...times].sort((a, b) => a - b);
}

async function storageKey(endpoint) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
  const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
  return KV_PREFIX + hex;
}

async function handleSchedule(request, env, origin, remove = false) {
  if (!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type") || "")) {
    throw new RequestError(415, "Envie a solicitação como JSON.");
  }
  const body = await readJson(request);
  if (!onlyKeys(body, remove ? ["subscription"] : ["subscription", "times"])) {
    throw new RequestError(400, "Campos de solicitação inválidos.");
  }
  const subscription = validateSubscription(body.subscription);
  const key = await storageKey(subscription.endpoint);
  if (remove) {
    await env.PUSH_STORE.delete(key);
    return reply({ ok: true }, 200, origin);
  }

  const now = Date.now();
  const times = validateTimes(body.times, now);
  const expiresAt = now + TTL_MILLISECONDS;
  await env.PUSH_STORE.put(key, JSON.stringify({ subscription, times, expiresAt }), {
    expirationTtl: TTL_SECONDS,
  });
  return reply({ ok: true, expiresAt }, 200, origin);
}

async function deliverDue(key, env, now) {
  const record = await env.PUSH_STORE.get(key, { type: "json" });
  if (!record) return;
  if (typeof record !== "object" || Array.isArray(record)
      || !Number.isSafeInteger(record.expiresAt) || record.expiresAt <= now
      || !Array.isArray(record.times)) {
    await env.PUSH_STORE.delete(key);
    return;
  }

  const due = [];
  const future = [];
  for (const time of record.times) {
    if (!Number.isSafeInteger(time)) continue;
    if (time <= now) {
      if (now - time <= MAX_PUSH_LATENESS) due.push(time);
    } else if (time < record.expiresAt) {
      future.push(time);
    }
  }
  if (!due.length && future.length === record.times.length) return;

  const remainingTtl = Math.floor((record.expiresAt - now) / 1000);
  if (remainingTtl < 60) {
    await env.PUSH_STORE.delete(key);
  } else {
    await env.PUSH_STORE.put(key, JSON.stringify({ ...record, times: future }), {
      expirationTtl: remainingTtl,
    });
  }

  for (const time of due) {
    try {
      const sent = await sendPushNotification(
        record.subscription,
        {
          title: "Lembrete agendado",
          body: "Abra o app para consultar a agenda.",
          url: "meus-protocolos.html",
        },
        {
          publicKey: env.VAPID_PUBLIC_KEY,
          privateKey: env.VAPID_PRIVATE_KEY,
          subject: env.VAPID_SUBJECT,
        },
        { ttl: 300, urgency: "normal", topic: await topicFromString(`${key}:${time}`) },
      );
      if (!sent) await env.PUSH_STORE.delete(key);
    } catch (error) {
      console.error("push_delivery_failed", {
        status: Number.isInteger(error?.statusCode) ? error.statusCode : null,
      });
    }
  }
}

async function processRecordSafely(key, env, now) {
  try {
    await deliverDue(key.name, env, now);
  } catch (error) {
    console.error("push_schedule_processing_failed", { name: error?.name || "Error" });
  }
}

async function scheduled(env) {
  if (!env.VAPID_PUBLIC_KEY || !env.VAPID_PRIVATE_KEY || !env.VAPID_SUBJECT) {
    console.error("push_worker_vapid_not_configured");
    return;
  }

  let cursor;
  do {
    const page = await env.PUSH_STORE.list({ prefix: KV_PREFIX, limit: 1000, cursor });
    for (let offset = 0; offset < page.keys.length; offset += 10) {
      await Promise.all(page.keys.slice(offset, offset + 10)
        .map(key => processRecordSafely(key, env, Date.now())));
    }
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    const origin = request.headers.get("Origin");
    if (!env.ALLOWED_ORIGIN || origin !== env.ALLOWED_ORIGIN) {
      return new Response("Origem não autorizada.", { status: 403, headers: { "Vary": "Origin" } });
    }
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: headersFor(origin) });
    }
    if (path === "/vapid-public-key" && request.method === "GET") {
      if (!env.VAPID_PUBLIC_KEY) return reply({ error: "Worker ainda não configurado." }, 503, origin);
      return reply({ publicKey: env.VAPID_PUBLIC_KEY }, 200, origin);
    }
    if (path === "/schedule" && (request.method === "POST" || request.method === "DELETE")) {
      const ip = request.headers.get("CF-Connecting-IP") || "local-dev";
      const { success } = await env.PUSH_RATE_LIMIT.limit({ key: ip });
      if (!success) return reply({ error: "Muitas solicitações. Tente novamente em um minuto." }, 429, origin);
    }
    if (path === "/schedule" && request.method === "POST") {
      try {
        return await handleSchedule(request, env, origin);
      } catch (error) {
        if (error instanceof RequestError) return reply({ error: error.message }, error.status, origin);
        console.error("push_schedule_write_failed");
        return reply({ error: "Não foi possível salvar a agenda." }, 500, origin);
      }
    }
    if (path === "/schedule" && request.method === "DELETE") {
      try {
        return await handleSchedule(request, env, origin, true);
      } catch (error) {
        if (error instanceof RequestError) return reply({ error: error.message }, error.status, origin);
        console.error("push_schedule_delete_failed");
        return reply({ error: "Não foi possível cancelar a agenda." }, 500, origin);
      }
    }
    return reply({ error: "Rota não encontrada." }, 404, origin);
  },

  async scheduled(_controller, env) {
    await scheduled(env);
  },
};
