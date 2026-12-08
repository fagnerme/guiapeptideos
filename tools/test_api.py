import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools.gerar_api import carregar_resultados, construir
from tools import atualizar
from tools.atualizar import _status_fontes


class ApiTests(unittest.TestCase):
    def test_identidade_compartilhada_preserva_registros_e_consultas_individuais(self):
        catalogo = [("Ativo A", "Aprovado", "ativo"), ("Ativo B", "Aprovado", "ativo"),
                    ("Outro", "Fase 1", "outro")]
        peptideos = [
            {"nome": "Ativo A", "_identidadeConfirmada": "ativo-a"},
            {"nome": "Ativo B", "_identidadeConfirmada": "ativo-a"},
            {"nome": "Outro"},
        ]
        live = {"itens": {"ativo-a": {"ensaios": 3}, "ativo-b": {"ensaios": 7}}}
        resultado = construir(live, peptideos, catalogo)
        itens = {item["id"]: item for item in resultado["items"]}
        self.assertEqual("ativo-a", itens["ativo-a"]["identityGroup"])
        self.assertEqual("ativo-a", itens["ativo-b"]["identityGroup"])
        self.assertIsNone(itens["outro"]["identityGroup"])
        self.assertEqual(3, itens["ativo-a"]["research"]["clinicalTrials"]["counts"]["studies"])
        self.assertEqual(7, itens["ativo-b"]["research"]["clinicalTrials"]["counts"]["studies"])
        self.assertEqual([{"id": "ativo-a", "members": [itens["ativo-a"], itens["ativo-b"]]}],
                         resultado["identityGroups"])
        peptideos[1]["_forma"] = {"original": "Outro sal"}
        with self.assertRaisesRegex(ValueError, "identidade confirmada inválida"):
            construir(live, peptideos, catalogo)
        del peptideos[1]["_forma"]
        with self.assertRaisesRegex(ValueError, "identidade confirmada inválida"):
            construir(live, peptideos + [{"nome": "Ativo-A"}],
                      catalogo + [("Ativo-A", "Aprovado", "outro")])
        peptideos[1]["_identidadeConfirmada"] = "inexistente"
        with self.assertRaisesRegex(ValueError, "identidade confirmada inválida"):
            construir(live, peptideos, catalogo)

    def test_nivel_da_selecao_nao_inclui_versoes_antigas_ou_estudos_nao_classificados(self):
        estudos = [
            {"nct": "NCT12345678", "titulo": "Estudo A", "linhas": [], "nivel_evidencia": "humanos"},
            {"nct": "NCT87654321", "titulo": "Estudo B", "linhas": [], "nivel_evidencia": None,
             "historico": [{"nct": "NCT87654321", "nivel_evidencia": "humanos"}]},
        ]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text('["exemplo"]', encoding="utf-8")
            arquivo = raiz / "exemplo.json"
            arquivo.write_text(json.dumps({"consultado_em": "2026-01-01", "estudos": estudos}), encoding="utf-8")
            selecao = carregar_resultados(raiz)["exemplo"]
            self.assertEqual("humanos", selecao["highestLevelInSelection"])
            self.assertEqual(["humanos"], selecao["levelsInSelection"])
            self.assertEqual(2, len(selecao["studies"]))
            estudos[0]["nivel_evidencia"] = None
            arquivo.write_text(json.dumps({"consultado_em": "2026-01-01", "estudos": estudos}), encoding="utf-8")
            selecao = carregar_resultados(raiz)["exemplo"]
            self.assertIsNone(selecao["highestLevelInSelection"])
            self.assertEqual([], selecao["levelsInSelection"])

    def test_grupo_inclui_medicamento_ausente_do_catalogo_editorial(self):
        peptideos = [
            {"nome": "Ativo A", "fase": "Aprovado", "_identidadeConfirmada": "ativo-a"},
            {"nome": "Ativo B", "fase": "Aprovado", "_med": "biologico",
             "_identidadeConfirmada": "ativo-a"},
        ]
        resultado = construir({"itens": {"ativo-a": {"ensaios": 3}, "ativo-b": {"ensaios": 7}}},
                              peptideos, [("Ativo A", "Aprovado", "ativo")])
        itens = {item["id"]: item for item in resultado["items"]}
        self.assertEqual({"ativo-a", "ativo-b"}, set(itens))
        self.assertEqual([itens["ativo-a"], itens["ativo-b"]], resultado["identityGroups"][0]["members"])
        self.assertEqual(7, itens["ativo-b"]["research"]["clinicalTrials"]["counts"]["studies"])

    def test_api_preserva_resultados_e_nao_atribui_estudo_a_ficha_ambigua(self):
        nomes = [("Exemplo", "Fase 2", "example"), ("CJC-1295 sem DAC", "Em investigação", "cjc")]
        peptideos = [{"nome": "Exemplo"}, {"nome": "CJC-1295 sem DAC", "_coletaAmbigua": True}]
        estudo = {"queriedAt": "2026-01-01", "studies": [{"id": "NCT12345678", "level": "humanos",
                   "source": "https://clinicaltrials.gov/study/NCT12345678", "context": ["Placebo: 2"]}]}
        resultados = {"exemplo": estudo, "cjc-1295-sem-dac": estudo}
        itens = {x["name"]: x for x in construir({}, peptideos, nomes, resultados)["items"]}
        self.assertEqual(estudo, itens["Exemplo"]["research"]["clinicalTrials"]["structuredResults"])
        self.assertIsNone(itens["CJC-1295 sem DAC"]["research"]["clinicalTrials"]["structuredResults"])

    def test_resultado_invalido_interrompe_exportacao(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text('["exemplo"]', encoding="utf-8")
            (raiz / "exemplo.json").write_text(json.dumps({
                "consultado_em": "2026-01-01",
                "estudos": [{"nct": "invalid", "titulo": "Estudo", "linhas": []}],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "estudo estruturado inválido"):
                carregar_resultados(raiz)

    def test_dados_ambiguos_nao_sao_atribuidos_as_fichas_cjc_ou_endereco_antigo(self):
        nomes = ("Ipamorelina / CJC-1295", "CJC-1295 com DAC", "CJC-1295 sem DAC", "Ipamorelina")
        flags = ("_desambiguacao", "_coletaAmbigua", "_coletaAmbigua", None)
        peptideos = [
            {"nome": nome, **({flag: True} if flag else {})}
            for nome, flag in zip(nomes, flags)
        ]
        live = {"itens": {atualizar.slug(nome): {"ensaios": 123, "fdaAprovacao": "registro"}
                          for nome in nomes}}
        catalogo = [(nome, "Em investigação", nome) for nome in nomes]
        itens = {item["name"]: item for item in construir(live, peptideos, catalogo)["items"]}
        for nome in nomes[:3]:
            self.assertIsNone(itens[nome]["research"]["clinicalTrials"]["counts"]["studies"])
            self.assertEqual("not_verified", itens[nome]["regulatory"]["fda"]["result"])
        self.assertEqual(123, itens["Ipamorelina"]["research"]["clinicalTrials"]["counts"]["studies"])

    def test_published_snapshot_has_stable_unique_ids_and_expected_shape(self):
        path = pathlib.Path(__file__).resolve().parent.parent / "api" / "v1" / "catalog.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        items = result["items"]
        ids = [item["id"] for item in items]
        self.assertEqual(result["apiVersion"], "1.0.0")
        self.assertEqual(result["access"], "public_free_read_only")
        self.assertTrue(items)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all({"id", "name", "category", "phase", "regulatory", "research"} <= item.keys() for item in items))

    def test_source_failure_keeps_last_complete_timestamp(self):
        result = _status_fontes(
            {"fontesStatus": {"clinicalTrials": {"ultimaConsultaCompletaEm": "2026-11-17T00:00:00+00:00"}}},
            ["fase2"],
            "2026-11-24T00:00:00+00:00",
        )
        self.assertEqual(result["clinicalTrials"]["status"], "parcial")
        self.assertEqual(result["clinicalTrials"]["ultimaConsultaCompletaEm"], "2026-11-17T00:00:00+00:00")
        self.assertEqual(result["clinicalTrials"]["consultasSemResposta"], ["fase2"])
        self.assertEqual(result["pubmed"]["status"], "ok")

    def test_global_anvisa_failure_does_not_mark_other_sources_failed(self):
        result = _status_fontes({}, [], "2026-11-24T00:00:00+00:00", anvisa_falhou=True)
        self.assertEqual(result["anvisa"]["status"], "falha")
        self.assertEqual(result["anvisa"]["consultasSemResposta"], ["anvisa"])
        self.assertEqual(result["fda"]["status"], "ok")

    def test_partial_canada_lookup_preserves_last_complete_timestamp(self):
        anterior = "2026-11-17T00:00:00+00:00"
        result = _status_fontes(
            {"fontesStatus": {"healthCanada": {"ultimaConsultaCompletaEm": anterior}}},
            [], "2026-11-24T00:00:00+00:00", canada_parcial=True,
        )
        self.assertEqual(result["healthCanada"]["status"], "parcial")
        self.assertEqual(result["healthCanada"]["ultimaConsultaCompletaEm"], anterior)
        self.assertEqual(result["fda"]["status"], "ok")

    def test_failed_fda_collection_does_not_invent_zero_records(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "dados" / "revisao-pendente.js").write_text("const REVISAO_PENDENTE = {};", encoding="utf-8")
            saida = raiz / "dados" / "live-data.json"
            coleta = {"fdaRegistros": atualizar.FALHA, "fdaAprovacao": atualizar.FALHA,
                      "canada": {"situacao": "consulta_parcial", "parcial": True}}
            with patch.object(atualizar, "raiz", raiz), patch.object(atualizar, "SAIDA", saida), \
                 patch.object(atualizar, "catalogo", return_value=[("Exemplo", "Fase 1", "example")]), \
                 patch.object(atualizar, "coletar_anvisa", return_value={"exemplo": {"situacao": "sem_registro"}}), \
                 patch.object(atualizar, "ema_base", return_value=[]), \
                 patch.object(atualizar, "coletar", return_value=coleta), \
                 patch("sys.argv", ["atualizar.py"]):
                atualizar.main()
                atualizar.main()
            item = json.loads(saida.read_text(encoding="utf-8"))["itens"]["exemplo"]
            self.assertNotIn("fdaRegistros", item)
            self.assertFalse(item["fdaOk"])
            self.assertEqual("parcial", item["fontesStatus"]["healthCanada"]["status"])
            self.assertIsNone(item["fontesStatus"]["healthCanada"]["ultimaConsultaCompletaEm"])

    def test_partial_source_failure_is_visible_and_old_success_date_is_preserved(self):
        live = {
            "geradoEm": "2026-11-24T13:44:15+00:00",
            "execucao": {"status": "concluida_com_falhas", "consultasSemResposta": 44},
            "itens": {
                "semaglutida": {
                    "ensaios": 10,
                    "fontesStatus": {
                        "clinicalTrials": {
                            "status": "parcial",
                            "tentadoEm": "2026-11-24T13:40:00+00:00",
                            "ultimaConsultaCompletaEm": "2026-11-17T13:40:00+00:00",
                            "consultasSemResposta": ["fase2"],
                        }
                    },
                }
            },
        }
        result = construir(live, [{"nome": "Semaglutida", "categoria": "Metabolismo", "protocolo": "omit"}],
                           [("Semaglutida", "Aprovado", "semaglutide")])
        item = result["items"][0]
        self.assertEqual(item["research"]["clinicalTrials"]["collection"]["status"], "parcial")
        self.assertEqual(item["research"]["clinicalTrials"]["collection"]["unansweredQueries"], ["fase2"])
        self.assertEqual(item["research"]["clinicalTrials"]["collection"]["lastCompleteAt"], "2026-11-17T13:40:00+00:00")
        self.assertNotIn("protocol", item)

    def test_legacy_research_metrics_are_marked_untracked(self):
        result = construir(
            {"itens": {"semaglutida": {"ensaios": 10}}},
            [{"nome": "Semaglutida", "categoria": "Metabolismo"}],
            [("Semaglutida", "Aprovado", "semaglutide")],
        )
        item = result["items"][0]
        self.assertEqual(item["research"]["clinicalTrials"]["collection"]["status"], "legacy_untracked")
        self.assertIsNone(item["research"]["clinicalTrials"]["collection"]["lastCompleteAt"])


if __name__ == "__main__":
    unittest.main()
