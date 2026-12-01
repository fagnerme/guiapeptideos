import functools
import http.server
import json
import pathlib
import threading
import unittest

from playwright.sync_api import Error, sync_playwright


RAIZ = pathlib.Path(__file__).resolve().parent.parent
IMPORT_PUSH = 'import { isPushServiceEndpoint, sendPushNotification, topicFromString } from "@mmmike/web-push/send";'


class Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class WorkerPush(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Silencioso, directory=str(RAIZ))
        )
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.servidor.server_port}/"
        cls.playwright = sync_playwright().start()
        try:
            cls.navegador = cls.playwright.chromium.launch()
        except Error as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            cls.navegador = cls.playwright.chromium.launch(channel="msedge")

    @classmethod
    def tearDownClass(cls):
        cls.navegador.close()
        cls.playwright.stop()
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def test_worker_validates_storage_and_sends_generic_push(self):
        ctx = self.navegador.new_context(service_workers="block", bypass_csp=True)
        try:
            page = ctx.new_page()
            page.goto(self.base + "404.html")
            page.evaluate("""() => {
                window.__sentPushes = [];
                window.__pushTestStubs = {
                    isPushServiceEndpoint(endpoint) {
                        try {
                            const url = new URL(endpoint);
                            return url.protocol === "https:" && url.hostname === "fcm.googleapis.com";
                        } catch { return false; }
                    },
                    async sendPushNotification(subscription, payload, vapid, options) {
                        window.__sentPushes.push({ subscription, payload, vapid, options });
                        return true;
                    },
                    async topicFromString(value) {
                        return "topic-" + value.length;
                    }
                };
                const store = new Map();
                window.__pushStore = store;
                window.__pushEnv = {
                    ALLOWED_ORIGIN: "https://site.example",
                    VAPID_PUBLIC_KEY: "public",
                    VAPID_PRIVATE_KEY: "private",
                    VAPID_SUBJECT: "https://site.example/",
                    PUSH_RATE_LIMIT: { limit: async () => ({ success: true }) },
                    PUSH_STORE: {
                        async put(key, value, options) {
                            store.set(key, { value, options });
                        },
                        async get(key, options) {
                            const item = store.get(key);
                            if (!item) return null;
                            return options?.type === "json" ? JSON.parse(item.value) : item.value;
                        },
                        async delete(key) { store.delete(key); },
                        async list({ prefix, limit }) {
                            const keys = [...store.keys()].filter(key => key.startsWith(prefix))
                                .slice(0, limit).map(name => ({ name }));
                            return { keys, list_complete: true, cursor: "" };
                        }
                    }
                };
            }""")

            source = (RAIZ / "worker" / "src" / "index.js").read_text(encoding="utf-8")
            self.assertIn(IMPORT_PUSH, source)
            source = source.replace(
                IMPORT_PUSH,
                "const { isPushServiceEndpoint, sendPushNotification, topicFromString } = window.__pushTestStubs;",
                1,
            ).replace("export default {", "window.__pushWorker = {", 1)
            page.add_script_tag(content=source, type="module")
            page.wait_for_function("Boolean(window.__pushWorker)")

            resultado = page.evaluate("""async () => {
                const worker = window.__pushWorker, env = window.__pushEnv;
                const subscription = {
                    endpoint: "https://fcm.googleapis.com/fcm/send/test-token",
                    keys: { p256dh: "public-key", auth: "auth-secret" }
                };
                const times = [Date.now() + 60_000, Date.now() + 120_000];
                const request = (path, method, origin, body) => ({
                    url: "https://worker.example" + path,
                    method,
                    headers: new Headers({ Origin: origin, ...(body ? { "Content-Type": "application/json" } : {}) }),
                    body: body ? new Blob([JSON.stringify(body)]).stream() : null
                });
                const send = (origin, body) => worker.fetch(
                    request("/schedule", "POST", origin, body), env
                );
                const saved = await send("https://site.example", { subscription, times });
                const savedBody = await saved.json();
                const key = [...window.__pushStore.keys()][0];
                const stored = JSON.parse(window.__pushStore.get(key).value);
                const ttl = window.__pushStore.get(key).options.expirationTtl;
                const rejectedFields = await send("https://site.example", {
                    subscription, times, name: "private substance", dose: "private dose"
                });
                const rejectedOrigin = await send("https://evil.example", { subscription, times });
                const limitOriginal = env.PUSH_RATE_LIMIT.limit;
                env.PUSH_RATE_LIMIT.limit = async () => ({ success: false });
                const throttled = await send("https://site.example", { subscription, times });
                env.PUSH_RATE_LIMIT.limit = limitOriginal;
                const publicKeyResponse = await worker.fetch(
                    request("/vapid-public-key", "GET", "https://site.example"), env
                );
                const publicKeyBody = await publicKeyResponse.json();

                stored.times = [Date.now() - 30_000];
                await env.PUSH_STORE.put(key, JSON.stringify(stored), { expirationTtl: ttl });
                await worker.scheduled({}, env, {});
                const afterCron = await env.PUSH_STORE.get(key, { type: "json" });
                const sent = window.__sentPushes;
                const deleted = await worker.fetch(
                    request("/schedule", "DELETE", "https://site.example", { subscription }), env
                );
                return {
                    savedStatus: saved.status, savedBody, stored, ttl,
                    rejectedFields: rejectedFields.status, rejectedOrigin: rejectedOrigin.status,
                    throttled: throttled.status,
                    publicKeyStatus: publicKeyResponse.status, publicKeyBody,
                    afterCron, sent, deleteStatus: deleted.status, remainingRecords: window.__pushStore.size
                };
            }""")

            self.assertEqual(200, resultado["savedStatus"])
            self.assertEqual(30 * 24 * 60 * 60, resultado["ttl"])
            self.assertEqual({"subscription", "times", "expiresAt"}, set(resultado["stored"]))
            self.assertEqual({"endpoint", "keys"}, set(resultado["stored"]["subscription"]))
            self.assertEqual(403, resultado["rejectedOrigin"])
            self.assertEqual(400, resultado["rejectedFields"])
            self.assertEqual(429, resultado["throttled"])
            self.assertEqual(200, resultado["publicKeyStatus"])
            self.assertEqual("public", resultado["publicKeyBody"]["publicKey"])
            self.assertEqual([], resultado["afterCron"]["times"])
            self.assertEqual(1, len(resultado["sent"]))
            self.assertEqual("Lembrete agendado", resultado["sent"][0]["payload"]["title"])
            self.assertNotIn("private substance", json.dumps(resultado["sent"], ensure_ascii=False))
            self.assertNotIn("private dose", json.dumps(resultado["sent"], ensure_ascii=False))
            self.assertEqual(200, resultado["deleteStatus"])
            self.assertEqual(0, resultado["remainingRecords"])
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
