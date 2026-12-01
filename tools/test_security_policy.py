import base64
import hashlib
import html
import re
import unittest

from tools.security_policy import INLINE_BOOTSTRAP_PERMITIDO, POLITICA_CSP, aplicar_csp


class PoliticaSeguranca(unittest.TestCase):
    def test_aplica_politica_e_substitui_meta_anterior(self):
        pagina = '<html><head><meta http-equiv="Content-Security-Policy" content="default-src *"></head></html>'
        segura = aplicar_csp(pagina)
        self.assertIn("script-src-attr &#x27;none&#x27;", segura)
        self.assertNotIn("default-src *", segura)
        self.assertEqual(1, segura.count("Content-Security-Policy"))

    def test_recusa_script_executavel_inline(self):
        with self.assertRaisesRegex(ValueError, "Script inline não autorizado"):
            aplicar_csp("<html><head></head><body><script>alert(1)</script></body></html>")

    def test_permite_somente_bootstrap_offline_com_hash(self):
        codigo = "\n" + INLINE_BOOTSTRAP_PERMITIDO + "\n"
        pagina = f"<html><head></head><body><script>{codigo}</script></body></html>"
        segura = html.unescape(aplicar_csp(pagina))
        digest = base64.b64encode(hashlib.sha256(codigo.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("'sha256-" + digest + "'", segura)

    def test_recusa_manipulador_de_evento_inline(self):
        with self.assertRaisesRegex(ValueError, "Manipulador de evento inline"):
            aplicar_csp('<html><head></head><body><button onclick="x()">ok</button></body></html>')

    def test_permite_origem_https_configurada_para_worker_de_push(self):
        pagina = '<html><head><meta name="push-api" content="https://push.example.workers.dev"></head></html>'
        segura = html.unescape(aplicar_csp(pagina))
        self.assertIn("connect-src 'self' https://push.example.workers.dev", segura)

    def test_recusa_origem_insegura_ou_com_caminho_para_worker(self):
        for origem in ("http://push.example.workers.dev", "https://push.example.workers.dev/api"):
            with self.subTest(origem=origem):
                pagina = f'<html><head><meta name="push-api" content="{origem}"></head></html>'
                with self.assertRaisesRegex(ValueError, "origem do Worker"):
                    aplicar_csp(pagina)

    def test_preserva_bloco_de_dados_json_nao_executavel(self):
        pagina = '<html><head></head><body><script type="application/json">{"ok":true}</script></body></html>'
        self.assertIn(POLITICA_CSP, html.unescape(aplicar_csp(pagina)))


if __name__ == "__main__":
    unittest.main()
