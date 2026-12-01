"""Verifica a transparência das fontes nas fichas estáticas."""
import unittest

from tools.gerar_fichas import html_dados_embutidos, html_resumo_auto, html_riscos_auto, html_status_auto


class FontesEstaticas(unittest.TestCase):
    def test_dados_embutidos_nao_podem_fechar_o_elemento_script(self):
        html = html_dados_embutidos("teste", {"nome": "</script><script>malicioso</script>"})
        self.assertEqual(1, html.count("</script>"))
        self.assertIn("\\u003c/script>", html)

    def test_coleta_parcial_e_falha_nao_parecem_consultas_completas(self):
        dados = {
            "ensaios": 3, "artigosAno": 2, "fdaOk": True, "bula": None,
            "fontesStatus": {
                "clinicalTrials": {"status": "parcial", "tentadoEm": "2026-11-26T12:00:00Z",
                                   "ultimaConsultaCompletaEm": "2026-11-17T12:00:00Z"},
                "fda": {"status": "falha", "tentadoEm": "2026-11-26T12:00:00Z"},
                "pubmed": {"status": "ok", "tentadoEm": "2026-11-26T12:00:00Z"},
            },
        }
        resumo = html_resumo_auto(dados, "exemplo")
        self.assertIn("Consulta parcial", resumo)
        self.assertIn("2026-11-17 12:00 UTC", resumo)
        self.assertIn("Alguns dados podem ser de consultas anteriores", resumo)
        riscos = html_riscos_auto(dados, "exemplo")
        self.assertIn("Consulta falhou", riscos)
        self.assertIn("Nenhum rótulo FDA está disponível", riscos)
        self.assertNotIn("Nenhum rótulo FDA foi localizado", riscos)
        self.assertIn("Consulta falhou", html_status_auto(dados, "exemplo"))

    def test_ausencia_de_metadados_nao_e_tratada_como_sucesso(self):
        dados = {"ensaios": 1, "bula": None}
        for html in (html_resumo_auto(dados, "exemplo"), html_riscos_auto(dados, "exemplo"),
                     html_status_auto(dados, "exemplo")):
            self.assertIn("Estado da consulta não registrado", html)


if __name__ == "__main__":
    unittest.main()
