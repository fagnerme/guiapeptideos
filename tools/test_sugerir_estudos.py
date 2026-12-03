import copy
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import publicar_resultados as publicacao
from tools import sugerir_estudos as robot


def registro():
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT12345678", "briefTitle": "Study"},
            "conditionsModule": {"conditions": ["Obesity"]},
            "designModule": {"enrollmentInfo": {"type": "ACTUAL", "count": 100}},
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
