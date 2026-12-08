"""Verifica a transparência das fontes nas fichas estáticas."""
import unittest
import pathlib
import tempfile
from unittest.mock import patch

from tools import gerar_fichas
from tools import atualizar
from tools.gerar_fichas import html_contexto_ativo, html_dados_embutidos, html_resumo_auto, html_riscos_auto, html_status_auto, registro_historico_forma


class FontesEstaticas(unittest.TestCase):
    def test_nivel_de_cada_registro_e_exibido_sem_inferir_beneficio(self):
        dados = {
            "consultado_em": "2026-01-01",
            "estudos": [
                {"nct": "NCT12345678", "titulo": "Estudo A", "atualizado_em": None,
                 "nivel_evidencia": "humanos", "linhas": []},
                {"nct": "NCT87654321", "titulo": "Estudo B", "atualizado_em": None, "linhas": [],
                 "preservado": True, "consultado_em_registro": "2025-01-01"},
            ],
        }
        html = gerar_fichas.html_resultados_estudos(dados)
        self.assertIn("Estudo em humanos", html)
        self.assertIn("Nível do estudo não classificado", html)
        self.assertIn("não avalia a qualidade do estudo nem comprova benefício", html)
        self.assertIn("Registro anterior preservado", html)
        self.assertIn("2025-01-01", html)
        self.assertIn("https://clinicaltrials.gov/study/NCT12345678", html)

    def test_coleta_automatica_nao_associa_nomes_ambiguos_de_cjc(self):
        completo = {atualizar.slug(n): termo for n, _, termo in atualizar.catalogo()}
        coletavel = {atualizar.slug(n): termo for n, _, termo in atualizar.catalogo_coletavel()}
        self.assertEqual("ipamorelin", coletavel["ipamorelina"])
        for slug in ("ipamorelina-cjc-1295", "cjc-1295-com-dac", "cjc-1295-sem-dac"):
            self.assertIn(slug, completo)
            self.assertNotIn(slug, coletavel)

    def test_cache_de_catalogo_nao_esconde_mudancas_nas_entradas(self):
        arquivos = ["dados/aprovacoes-formas.js", "dados/data.js", "js/core.js"]
        for alterado in arquivos:
            with self.subTest(alterado=alterado), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                for caminho in arquivos:
                    arquivo = raiz / caminho
                    arquivo.parent.mkdir(parents=True, exist_ok=True)
                    arquivo.write_text("primeira versão", encoding="utf-8")
                with patch.object(gerar_fichas, "raiz", raiz), \
                     patch.object(gerar_fichas, "SCRIPTS", arquivos), \
                     patch.object(gerar_fichas, "CACHE", raiz / "cache.json"), \
                     patch.object(gerar_fichas, "despejar", side_effect=[{"P": []}, None, None]):
                    gerar_fichas.carregar()
                    self.assertEqual([], gerar_fichas.carregar()["P"])
                    (raiz / alterado).write_text("versão atualizada", encoding="utf-8")
                    with self.assertRaisesRegex(SystemExit, "desatualizado"):
                        gerar_fichas.carregar()

    def test_cache_legado_sem_assinatura_completa_nao_e_utilizado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "dados" / "data.js").write_text("dados atuais", encoding="utf-8")
            cache = raiz / "cache.json"
            cache.write_text('{"P": [], "hashAprovacoesFormas": "antigo"}', encoding="utf-8")
            with patch.object(gerar_fichas, "raiz", raiz), \
                 patch.object(gerar_fichas, "SCRIPTS", ["dados/data.js"]), \
                 patch.object(gerar_fichas, "CACHE", cache), \
                 patch.object(gerar_fichas, "despejar", return_value=None):
                with self.assertRaisesRegex(SystemExit, "desatualizado"):
                    gerar_fichas.carregar()

    def test_registro_historico_nao_confirma_autorizacao_atual(self):
        texto = registro_historico_forma({"_forma": {"ano": 1978}, "fase": "Descontinuado"})
        self.assertIn("1978 como ano da primeira aprovação", texto)
        self.assertIn("retirada em pelo menos um país", texto)
        self.assertIn("não informa, por si só, a autorização atual", texto)

    def test_contexto_do_ativo_e_separado_da_forma(self):
        forma = {"nome": "Teste forma", "_grupoAtivo": "teste"}
        principal = {"nome": "Teste", "riscos": "Risco do ativo-base."}
        contexto = html_contexto_ativo(forma, principal)
        self.assertIn("não uma avaliação específica", contexto)
        self.assertIn("Risco do ativo-base.", contexto)
        self.assertIn("fichas/teste.html", contexto)
        self.assertEqual("", html_contexto_ativo(forma, dict(principal, _med="farmaco")))

    def test_dados_embutidos_nao_podem_fechar_o_elemento_script(self):
        html = html_dados_embutidos("teste", {"nome": "</script><script>malicioso</script>"})
        self.assertEqual(1, html.count("</script>"))
        self.assertIn("\\u003c/script>", html)

    def test_sinais_embutidos_nao_podem_fechar_o_elemento_script(self):
        html = gerar_fichas.html_sinais_embutidos("teste", [{"texto": "</script><script>malicioso</script>"}])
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
