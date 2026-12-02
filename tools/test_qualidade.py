import functools
import http.server
import pathlib
import threading
import unittest

from playwright.sync_api import Error, sync_playwright


RAIZ = pathlib.Path(__file__).resolve().parent.parent
PAGINAS_ACESSIBILIDADE = (
    "index.html",
    "calculadora.html",
    "meus-protocolos.html",
    "interacoes.html",
    "fichas/semaglutida.html",
    "revisao.html",
)
ORCAMENTOS_JS = {
    "index.html": 3_800_000,
    "calculadora.html": 3_300_000,
    "fichas/semaglutida.html": 5_000_000,
    "fichas/testosterone-cypionate.html": 5_000_000,
}


class Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class QualidadeDoSite(unittest.TestCase):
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

    def setUp(self):
        self.ctx = self.navegador.new_context(
            viewport={"width": 390, "height": 844}, service_workers="block"
        )
        self.ctx.add_init_script("""
            localStorage.setItem('onb_v1', '1');
            localStorage.setItem('consent-ads', 'nao');
            sessionStorage.setItem('apoio_exibido_v1', '1');
        """)
        self.ctx.route("https://**/*", lambda rota: rota.abort())

    def tearDown(self):
        self.ctx.close()

    def test_paginas_essenciais_tem_nomes_acessiveis_e_textos_alternativos(self):
        roles = ("button", "link", "textbox", "searchbox", "combobox", "checkbox", "radio")
        for pagina in PAGINAS_ACESSIBILIDADE:
            with self.subTest(pagina=pagina):
                pg = self.ctx.new_page()
                pg.goto(self.base + pagina, wait_until="load")
                pg.wait_for_timeout(250)
                self.assertGreaterEqual(pg.locator("h1").count(), 1, f"{pagina}: sem h1")
                self.assertEqual(1, pg.get_by_role("main").count(), f"{pagina}: landmark main inválido")
                for role in roles:
                    self.assertEqual(
                        0,
                        pg.get_by_role(role, name="", exact=True).count(),
                        f"{pagina}: elemento {role} sem nome acessível",
                    )
                sem_alt = pg.locator("img:not([alt])").count()
                self.assertEqual(0, sem_alt, f"{pagina}: imagem sem atributo alt")
                pg.close()

    def test_orcamentos_de_payload_e_renderizacao(self):
        ctx = self.navegador.new_context(
            viewport={"width": 390, "height": 844}, service_workers="block"
        )
        ctx.route("https://**/*", lambda rota: rota.abort())
        ctx.add_init_script("""
            window.__lcp = 0;
            new PerformanceObserver(lista => {
                for (const item of lista.getEntries()) window.__lcp = item.startTime;
            }).observe({ type: 'largest-contentful-paint', buffered: true });
        """)
        pg = ctx.new_page()
        try:
            for pagina, limite_js in ORCAMENTOS_JS.items():
                with self.subTest(pagina=pagina):
                    pg.bring_to_front()
                    pg.goto(self.base + pagina, wait_until="load", timeout=30000)
                    pg.wait_for_timeout(300)
                    for _ in range(50):
                        if pg.evaluate("window.__lcp") > 0:
                            break
                        pg.wait_for_timeout(100)
                    metricas = pg.evaluate("""() => {
                        const origem = location.origin;
                        const recursos = performance.getEntriesByType('resource')
                          .filter(r => r.name.startsWith(origem) && /\\.js(?:\\?|$)/.test(new URL(r.name).pathname))
                          .reduce((s, r) => s + r.decodedBodySize, 0);
                        return { js: recursos, dcl: performance.getEntriesByType('navigation')[0]?.domContentLoadedEventEnd,
                          lcp: window.__lcp, nos: document.getElementsByTagName('*').length };
                    }""")
                    self.assertLess(metricas["js"], limite_js, f"{pagina}: payload JS {metricas['js']} > {limite_js}")
                    self.assertGreater(metricas["lcp"], 0, f"{pagina}: LCP não medido")
                    self.assertLess(metricas["lcp"], 5000, f"{pagina}: LCP {metricas['lcp']:.0f} ms")
                    self.assertLess(metricas["nos"], 5000, f"{pagina}: DOM inesperadamente grande")
                    print(f"{pagina}: JS {metricas['js'] / 1_000_000:.2f} MB, LCP {metricas['lcp']:.0f} ms")
        finally:
            pg.close()
            ctx.close()


if __name__ == "__main__":
    unittest.main()
