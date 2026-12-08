import copy
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import publicar_resultados as publicacao
from tools import sugerir_estudos as robot
from tools.gerar_api import carregar_resultados


def registro():
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT12345678", "briefTitle": "Study"},
            "conditionsModule": {"conditions": ["Obesity"]},
            "designModule": {"studyType": "INTERVENTIONAL", "enrollmentInfo": {"type": "ACTUAL", "count": 100}},
            "eligibilityModule": {"sex": "ALL", "minimumAge": "18 Years"},
            "statusModule": {"lastUpdatePostDateStruct": {"date": "2025-01-02"}},
            "armsInterventionsModule": {"interventions": [{"type": "DRUG", "name": "Example"}]},
        },
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "type": "PRIMARY", "title": "Change in weight", "timeFrame": "Week 10",
            "description": "Change from baseline", "populationDescription": "Participants analyzed",
            "unitOfMeasure": "Percent", "paramType": "MEAN",
            "groups": [{"id": "A", "title": "Example + other drug", "description": "Combination"},
                       {"id": "B", "title": "Placebo", "description": "Placebo only"}],
            "classes": [
                {"title": "In trial", "categories": [{"measurements": [
                    {"groupId": "A", "value": "-10"}, {"groupId": "B", "value": "-2"}
                ]}]},
                {"title": "On treatment", "categories": [{"measurements": [
                    {"groupId": "A", "value": "-12"}, {"groupId": "B", "value": "-3"}
                ]}]},
            ],
        }]}},
    }


class SugestoesEstudosTests(unittest.TestCase):
    def test_sintese_mantem_grupos_periodos_e_combinacao(self):
        resultado = robot.resultado(registro(), "NCT12345678", "example")
        texto = resultado["desfechos_originais"][0]["texto_sugerido"]
        self.assertIn("In trial: Example + other drug: -10; Placebo: -2", texto)
        self.assertIn("On treatment: Example + other drug: -12; Placebo: -3", texto)
        self.assertIn("Week 10", texto)
        self.assertIn("Percent", texto)
        self.assertNotIn("eficaz", texto)

    def test_exige_intervencao_exata_e_resultados_primarios(self):
        estudo = registro()
        self.assertIsNone(robot.resultado(estudo, "NCT12345678", "exam"))
        estudo["protocolSection"]["armsInterventionsModule"]["interventions"][0]["type"] = "OTHER"
        self.assertIsNone(robot.resultado(estudo, "NCT12345678", "example"))
        estudo = registro()
        del estudo["resultsSection"]
        self.assertIsNone(robot.resultado(estudo, "NCT12345678", "example"))
        estudo = registro()
        estudo["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][0]["type"] = "SECONDARY"
        self.assertIsNone(robot.resultado(estudo, "NCT12345678", "example"))

    def test_rejeita_resultados_com_grupo_ou_identidade_incorreta(self):
        estudo = registro()
        with self.assertRaisesRegex(ValueError, "identificação"):
            robot.resultado(estudo, "NCT99999999", "example")
        estudo = copy.deepcopy(estudo)
        estudo["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][0]["classes"][0]["categories"][0]["measurements"][0]["groupId"] = "C"
        with self.assertRaisesRegex(ValueError, "grupo desconhecido"):
            robot.resultado(estudo, "NCT12345678", "example")

    def test_publicacao_preserva_contexto_e_nao_tira_conclusao(self):
        resultado = robot.resultado(registro(), "NCT12345678", "example")
        publico = publicacao.preparar({"consultado_em": "2026-01-01", "sugestoes": [resultado]})
        texto = "\n".join(publico["estudos"][0]["linhas"])
        for trecho in ("Obesity", "100", "18 Years", "Participants analyzed", "Combination",
                       "In trial: Example + other drug: -10; Placebo: -2",
                       "On treatment: Example + other drug: -12; Placebo: -3"):
            self.assertIn(trecho, texto)
        self.assertNotIn("eficaz", texto)

    def test_publicacao_sem_contexto_mostra_apenas_fonte(self):
        estudo = registro()
        del estudo["protocolSection"]["eligibilityModule"]
        resultado = robot.resultado(estudo, "NCT12345678", "example")
        publico = publicacao.preparar({"consultado_em": "2026-01-01", "sugestoes": [resultado]})
        texto = "\n".join(publico["estudos"][0]["linhas"])
        self.assertIn("faltam dados estruturados", texto)
        self.assertNotIn("-10", texto)

    def test_classifica_estudo_humano_com_intervencao_e_fonte_correspondentes(self):
        resultado = robot.resultado(registro(), "NCT12345678", "example")
        publico = publicacao.preparar({"consultado_em": "2026-01-01", "sugestoes": [resultado]}, "example")
        estudo = publico["estudos"][0]
        self.assertEqual("humanos", estudo["nivel_evidencia"])
        self.assertIn("Combination", "\n".join(estudo["linhas"]))

    def test_api_preserva_contexto_e_resultados_originais_do_estudo(self):
        original = registro()
        medida = original["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][0]
        medida["analyses"] = [{"pValue": "0.91", "paramValue": "-1", "description": "Inconclusive"}]
        resultado = robot.resultado(original, "NCT12345678", "example")
        publico = publicacao.preparar({"consultado_em": "2026-01-01", "sugestoes": [resultado]}, "example")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text('["example"]', encoding="utf-8")
            (raiz / "example.json").write_text(json.dumps(publico), encoding="utf-8")
            contexto = carregar_resultados(raiz)["example"]["studies"][0]["studyContext"]
        self.assertEqual(["Obesity"], contexto["conditions"])
        self.assertEqual("Example", contexto["interventions"][0]["name"])
        self.assertEqual(100, contexto["design"]["enrollmentInfo"]["count"])
        self.assertEqual("18 Years", contexto["eligibility"]["minimumAge"])
        self.assertEqual("Inconclusive", contexto["primaryOutcomes"][0]["analyses"][0]["description"])
        self.assertEqual("0.91", contexto["primaryOutcomes"][0]["analyses"][0]["pValue"])
        self.assertEqual("https://clinicaltrials.gov/study/NCT12345678", contexto["originalSource"])
        self.assertNotIn("texto_sugerido", contexto["primaryOutcomes"][0])

    def test_publicacao_preserva_estudo_removido_da_selecao_sem_estender_classificacao(self):
        anterior = robot.resultado(registro(), "NCT12345678", "example")
        primeiro = publicacao.preparar({"consultado_em": "2025-01-01", "sugestoes": [anterior]}, "example")
        for item in (None, {"consultado_em": "2026-01-01", "sugestoes": []}):
            with self.subTest(item=item), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                (raiz / "index.json").write_text('["example"]', encoding="utf-8")
                (raiz / "example.json").write_text(json.dumps(primeiro), encoding="utf-8")
                fila = {"itens": {"example": item} if item else {}}
                with patch.object(publicacao, "PASTA", raiz), \
                     patch.object(publicacao.sugerir_estudos, "carregar_fila", return_value=fila), \
                     patch.object(publicacao.sugerir_estudos.A, "catalogo_coletavel", return_value=[("Example", "Fase 2", "outro")]):
                    publicacao.gerar()
                dados = json.loads((raiz / "example.json").read_text(encoding="utf-8"))
                estudo = dados["estudos"][0]
                self.assertEqual(["example"], json.loads((raiz / "index.json").read_text(encoding="utf-8")))
                self.assertTrue(estudo["preservado"])
                self.assertEqual("2025-01-01", estudo["consultado_em_registro"])
                self.assertIsNone(estudo["nivel_evidencia"])
                self.assertEqual(primeiro["estudos"][0]["contexto_original"], estudo["contexto_original"])
                self.assertEqual("humanos", estudo["historico"][0]["nivel_evidencia"])
                api = carregar_resultados(raiz)["example"]["studies"][0]
                self.assertTrue(api["preserved"])
                self.assertEqual("2025-01-01", api["studyQueriedAt"])

    def test_publicacao_preserva_versoes_anteriores_sem_repetir_consultas_iguais(self):
        anterior = robot.resultado(registro(), "NCT12345678", "example")
        primeiro = publicacao.preparar({"consultado_em": "2025-01-01", "sugestoes": [anterior]}, "example")
        alterado = copy.deepcopy(anterior)
        alterado["desfechos_originais"][0]["analyses"] = [{"description": "Inconclusive"}]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text('["example"]', encoding="utf-8")
            (raiz / "example.json").write_text(json.dumps(primeiro), encoding="utf-8")
            fila = {"itens": {"example": {"consultado_em": "2026-01-01", "sugestoes": [alterado]}}}
            with patch.object(publicacao, "PASTA", raiz), \
                 patch.object(publicacao.sugerir_estudos, "carregar_fila", return_value=fila), \
                 patch.object(publicacao.sugerir_estudos.A, "catalogo_coletavel", return_value=[("Example", "Fase 2", "example")]):
                publicacao.gerar()
                estudo = json.loads((raiz / "example.json").read_text(encoding="utf-8"))["estudos"][0]
                self.assertEqual([primeiro["estudos"][0]], estudo["historico"])
                self.assertEqual("Inconclusive", estudo["contexto_original"]["desfechos_primarios"][0]["analyses"][0]["description"])
                fila["itens"]["example"]["consultado_em"] = "2026-02-01"
                publicacao.gerar()
                estudo = json.loads((raiz / "example.json").read_text(encoding="utf-8"))["estudos"][0]
                self.assertEqual(1, len(estudo["historico"]))
                self.assertEqual(estudo["historico"], carregar_resultados(raiz)["example"]["studies"][0]["previousVersions"])
                fila["itens"]["example"]["sugestoes"] = [anterior]
                publicacao.gerar()
                estudo = json.loads((raiz / "example.json").read_text(encoding="utf-8"))["estudos"][0]
                self.assertEqual(2, len(estudo["historico"]))
                self.assertEqual("Inconclusive", estudo["historico"][1]["contexto_original"]["desfechos_primarios"][0]["analyses"][0]["description"])

    def test_historico_invalido_nao_e_descartado(self):
        anterior = robot.resultado(registro(), "NCT12345678", "example")
        primeiro = publicacao.preparar({"consultado_em": "2025-01-01", "sugestoes": [anterior]}, "example")
        primeiro["estudos"][0]["historico"] = [{"nct": "NCT99999999"}]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text('["example"]', encoding="utf-8")
            caminho = raiz / "example.json"
            caminho.write_text(json.dumps(primeiro), encoding="utf-8")
            fila = {"itens": {"example": {"consultado_em": "2026-01-01", "sugestoes": [anterior]}}}
            with patch.object(publicacao, "PASTA", raiz), \
                 patch.object(publicacao.sugerir_estudos, "carregar_fila", return_value=fila), \
                 patch.object(publicacao.sugerir_estudos.A, "catalogo_coletavel", return_value=[("Example", "Fase 2", "example")]):
                with self.assertRaisesRegex(ValueError, "histórico de versões inválido"):
                    publicacao.gerar()
            self.assertEqual(primeiro, json.loads(caminho.read_text(encoding="utf-8")))

    def test_validacao_de_todas_as_fichas_antecede_gravacao(self):
        anterior = robot.resultado(registro(), "NCT12345678", "example")
        primeiro = publicacao.preparar({"consultado_em": "2025-01-01", "sugestoes": [anterior]}, "example")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            indice = raiz / "index.json"
            indice.write_text('["a", "z"]', encoding="utf-8")
            caminho = raiz / "a.json"
            caminho.write_text(json.dumps(primeiro), encoding="utf-8")
            (raiz / "z.json").write_text('{"consultado_em": "2025-01-01", "estudos": "invalido"}', encoding="utf-8")
            antes = caminho.read_bytes()
            indice_antes = indice.read_bytes()
            fila = {"itens": {"a": {"consultado_em": "2026-01-01", "sugestoes": [anterior]}}}
            with patch.object(publicacao, "PASTA", raiz), \
                 patch.object(publicacao.sugerir_estudos, "carregar_fila", return_value=fila), \
                 patch.object(publicacao.sugerir_estudos.A, "catalogo_coletavel", return_value=[("A", "Fase 2", "example")]):
                with self.assertRaisesRegex(ValueError, "resultados anteriores inválidos"):
                    publicacao.gerar()
            self.assertEqual(antes, caminho.read_bytes())
            self.assertEqual(indice_antes, indice.read_bytes())

    def test_arquivo_fora_do_indice_nao_e_sobrescrito(self):
        resultado = robot.resultado(registro(), "NCT12345678", "example")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "index.json").write_text("[]", encoding="utf-8")
            caminho = raiz / "example.json"
            caminho.write_text('{"dados": "preservar"}', encoding="utf-8")
            fila = {"itens": {"example": {"consultado_em": "2026-01-01", "sugestoes": [resultado]}}}
            with patch.object(publicacao, "PASTA", raiz), \
                 patch.object(publicacao.sugerir_estudos, "carregar_fila", return_value=fila), \
                 patch.object(publicacao.sugerir_estudos.A, "catalogo_coletavel", return_value=[("Example", "Fase 2", "example")]):
                with self.assertRaisesRegex(ValueError, "existente fora do índice"):
                    publicacao.gerar()
            self.assertEqual('{"dados": "preservar"}', caminho.read_text(encoding="utf-8"))

    def test_estudo_incompleto_ou_de_identidade_ambigua_nao_e_classificado(self):
        original = robot.resultado(registro(), "NCT12345678", "example")
        casos = [
            (original, None),
            (original, "outro"),
            ({**original, "fonte": "https://example.invalid"}, "example"),
            ({**original, "desenho": {"studyType": "INTERVENTIONAL", "enrollmentInfo": {"type": "ESTIMATED", "count": 100}}}, "example"),
            ({**original, "desenho": {"studyType": "EXPANDED_ACCESS", "enrollmentInfo": {"type": "ACTUAL", "count": 100}}}, "example"),
        ]
        for estudo, termo in casos:
            with self.subTest(estudo=estudo, termo=termo):
                publico = publicacao.preparar({"consultado_em": "2026-01-01", "sugestoes": [estudo]}, termo)
                self.assertIsNone(publico["estudos"][0]["nivel_evidencia"])

    def test_falha_preserva_consulta_anterior_e_progresso(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            estudos = raiz / "dados" / "estudos"
            estudos.mkdir(parents=True)
            (raiz / "tools" / "novos").mkdir(parents=True)
            (raiz / "dados" / "data.js").write_text('', encoding="utf-8")
            (estudos / "index.json").write_text('["example"]', encoding="utf-8")
            (estudos / "example.json").write_text('[{"nct": "NCT12345678"}]', encoding="utf-8")
            saida = raiz / "tools" / "novos" / "sugestoes-estudos.json"
            original = {"versao": 1, "itens": {"example": {"consultado_em": "2025-01-01", "sugestoes": []}}}
            saida.write_text(json.dumps(original), encoding="utf-8")
            with patch.object(robot, "RAIZ", raiz), patch.object(robot, "ESTUDOS", estudos), \
                    patch.object(robot, "SAIDA", saida), \
                    patch.object(robot.A, "catalogo", return_value=[("Example", "Fase 3", "example")]), \
                    patch.object(robot.A, "get", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "fila anterior preservada"):
                    robot.executar(1)
            self.assertEqual(original, json.loads(saida.read_text(encoding="utf-8")))

    def test_fila_invalida_nao_e_substituida(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = pathlib.Path(pasta) / "fila.json"
            arquivo.write_text('{"versao": 1, "itens": {"x": "inválido"}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "itens da fila"):
                robot.carregar_fila(arquivo)

    def test_roda_itens_nao_consultados_antes_de_repetir(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            estudos = raiz / "dados" / "estudos"
            estudos.mkdir(parents=True)
            (raiz / "tools" / "novos").mkdir(parents=True)
            (raiz / "dados" / "data.js").write_text('', encoding="utf-8")
            (estudos / "index.json").write_text('["example", "outro"]', encoding="utf-8")
            for nome in ("example", "outro"):
                (estudos / f"{nome}.json").write_text('[{"nct": "NCT12345678"}]', encoding="utf-8")
            saida = raiz / "tools" / "novos" / "sugestoes-estudos.json"
            catalogo = [("Example", "Fase 3", "example"), ("Outro", "Fase 3", "example")]
            with patch.object(robot, "RAIZ", raiz), patch.object(robot, "ESTUDOS", estudos), \
                    patch.object(robot, "SAIDA", saida), patch.object(robot.A, "catalogo", return_value=catalogo), \
                    patch.object(robot.A, "get", side_effect=lambda url: registro()):
                robot.executar(1)
                robot.executar(1)
            self.assertEqual({"example", "outro"}, set(robot.carregar_fila(saida)["itens"]))


if __name__ == "__main__":
    unittest.main()
