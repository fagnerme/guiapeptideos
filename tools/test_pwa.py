"""Testes offline com service worker e servidor local isolado."""
import functools
import http.server
import pathlib
import re
import threading
import tempfile
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright
from tools.versao_cache import verificar, versao_cache


RAIZ = pathlib.Path(__file__).resolve().parent.parent


class VersaoCache(unittest.TestCase):
    def test_versao_muda_com_conteudo_e_nao_com_valor_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "js").mkdir()
            arquivo = raiz / "js" / "app.js"
            arquivo.write_text("primeiro", encoding="utf-8")
            sw = 'const VERSAO = "guia-antiga";\nconst BASE = [];'
            primeira = versao_cache(raiz, sw)
            self.assertEqual(primeira, versao_cache(raiz, sw.replace("guia-antiga", primeira)))
            arquivo.write_text("segundo", encoding="utf-8")
            self.assertNotEqual(primeira, versao_cache(raiz, sw))
            self.assertNotEqual(primeira, versao_cache(raiz, sw + "\nnovo codigo"))

    def test_verificacao_detecta_conteudo_alterado_e_ignora_fim_de_linha(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "js").mkdir()
            arquivo = raiz / "js" / "app.js"
            arquivo.write_bytes(b"primeira\nsegunda\n")
            modelo = 'const VERSAO = "anterior";\nconst BASE = [];'
            versao = versao_cache(raiz, modelo)
            (raiz / "sw.js").write_text(modelo.replace("anterior", versao), encoding="utf-8")
            arquivo.write_bytes(b"primeira\r\nsegunda\r\n")
            self.assertEqual(versao, verificar(raiz))
            arquivo.write_bytes(b"primeira\r\nalterada\r\n")
            with self.assertRaisesRegex(ValueError, "Cache desatualizado"):
                verificar(raiz)


class ServidorPWA(http.server.ThreadingHTTPServer):
    sufixo = ""
    falhar = ""


class Manipulador(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        caminho = urlsplit(self.path).path
        if caminho == self.server.falhar:
            self.send_error(503)
            return
        if caminho == "/sw.js" and self.server.sufixo:
            texto = (RAIZ / "sw.js").read_text(encoding="utf-8")
            texto = re.sub(r'(const VERSAO = ")([^"]+)(")',
                           lambda m: m.group(1) + m.group(2) + self.server.sufixo + m.group(3),
                           texto, count=1)
            corpo = texto.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        super().do_GET()


class PWA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ServidorPWA(
            ("127.0.0.1", 0), functools.partial(Manipulador, directory=str(RAIZ))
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
        self.servidor.sufixo = self.servidor.falhar = ""
        self.ctx = self.navegador.new_context(viewport={"width": 390, "height": 800}, bypass_csp=True)
        self.ctx.add_init_script("""
            localStorage.setItem('onb_v1', '1');
            localStorage.setItem('consent-ads', 'nao');
            sessionStorage.setItem('apoio_exibido_v1', '1');
        """)
        self.pg = self.ctx.new_page()
        self.pg.goto(self.base + "index.html")
        self.pg.wait_for_function("navigator.serviceWorker.controller !== null", timeout=20000)

    def tearDown(self):
        self.ctx.close()
        self.servidor.sufixo = self.servidor.falhar = ""

    def test_catalogo_e_pagina_nao_visitada_offline(self):
        self.ctx.set_offline(True)
        self.pg.goto(self.base + "index.html")
        self.pg.locator("#aviso-conexao").wait_for(state="visible")
        self.assertIn("dados de fontes externas podem estar desatualizados", self.pg.locator("#aviso-conexao").inner_text())
        self.pg.locator("#busca").fill("Ozempic")
        self.pg.locator("#lista #semaglutida").wait_for(state="visible")
        self.pg.goto(self.base + "pagina-nao-visitada.html")
        self.assertIn("não está disponível offline", self.pg.locator("h1").inner_text())
        self.assertTrue(self.pg.url.endswith("/pagina-nao-visitada.html"))
        self.pg.goto(self.base + "fichas/pagina-nao-visitada.html")
        self.assertEqual(self.base + "index.html", self.pg.locator("#offline-catalogo").get_attribute("href"))
        self.pg.locator("#offline-catalogo").click()
        self.assertTrue(self.pg.url.endswith("/index.html"))
        falhou = self.pg.evaluate("""async () => {
            try { await fetch('dados/arquivo-inexistente.json'); return false; }
            catch { return true; }
        }""")
        self.assertTrue(falhou)

    def test_aviso_offline_some_ao_restaurar_conexao(self):
        self.ctx.set_offline(True)
        self.pg.evaluate("window.dispatchEvent(new Event('offline'))")
        self.pg.locator("#aviso-conexao").wait_for(state="visible")
        self.ctx.set_offline(False)
        self.pg.evaluate("window.dispatchEvent(new Event('online'))")
        self.pg.locator("#aviso-conexao").wait_for(state="detached")

    def test_ficha_visitada_preserva_dados_incorporados_offline(self):
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.pg.wait_for_function("document.querySelector('#resumo-auto section') !== null")
        resumo = self.pg.locator("#resumo-auto").text_content()
        self.assertIn("ClinicalTrials", resumo)
        self.ctx.set_offline(True)
        self.pg.reload()
        self.pg.wait_for_function("document.querySelector('#resumo-auto section') !== null")
        self.assertEqual(resumo, self.pg.locator("#resumo-auto").text_content())

    def test_ficha_de_forma_visitada_preserva_consulta_offline(self):
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        self.pg.locator(".locais-lista > li").first.wait_for()
        online = self.pg.locator(".locais-lista").first.text_content()
        self.assertTrue(self.pg.evaluate("typeof APROVACOES_FORMAS !== 'undefined'"))
        self.ctx.set_offline(True)
        self.pg.reload()
        self.pg.locator(".locais-lista > li").first.wait_for()
        self.assertTrue(self.pg.evaluate("typeof APROVACOES_FORMAS !== 'undefined'"))
        self.assertEqual(online, self.pg.locator(".locais-lista").first.text_content())

    def test_atualizacao_incompleta_preserva_cache_e_outros_apps(self):
        self.pg.evaluate("caches.open('guia-outro-app')")
        anterior = self.pg.evaluate("caches.keys().then(xs => xs.find(x => x.startsWith('guiapeptideos-')))")
        self.servidor.sufixo = "-falha"
        self.servidor.falhar = "/dados/data.js"
        self.pg.evaluate("""async () => {
            const reg = await navigator.serviceWorker.ready;
            window.estadosAtualizacao = [];
            reg.addEventListener('updatefound', () => {
                const novo = reg.installing;
                novo.addEventListener('statechange', () => window.estadosAtualizacao.push(novo.state));
            }, { once: true });
            await reg.update();
        }""")
        self.pg.wait_for_function("window.estadosAtualizacao.includes('redundant')", timeout=20000)
        self.assertIn(anterior, self.pg.evaluate("caches.keys()"))
        self.assertEqual("activated", self.pg.evaluate("navigator.serviceWorker.controller.state"))

        self.servidor.sufixo = "-sucesso"
        self.servidor.falhar = ""
        self.pg.evaluate("""async () => {
            const reg = await navigator.serviceWorker.ready;
            window.estadosAtualizacao = [];
            reg.addEventListener('updatefound', () => {
                const novo = reg.installing;
                novo.addEventListener('statechange', () => window.estadosAtualizacao.push(novo.state));
            }, { once: true });
            await reg.update();
        }""")
        self.pg.wait_for_function("window.estadosAtualizacao.includes('activated')", timeout=20000)
        chaves = self.pg.evaluate("caches.keys()")
        self.assertIn("guia-outro-app", chaves)
        self.assertNotIn(anterior, chaves)


if __name__ == "__main__":
    unittest.main()
