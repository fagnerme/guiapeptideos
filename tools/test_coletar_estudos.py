import contextlib
import copy
import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import coletar_estudos as coletor


def estudo():
    return {"protocolSection": {
        "identificationModule": {"nctId": "NCT12345678", "briefTitle": "Study"},
        "statusModule": {},
        "designModule": {"enrollmentInfo": {"count": 20}, "phases": ["PHASE2"]},
        "conditionsModule": {"conditions": ["Obesity"]},
        "armsInterventionsModule": {
            "interventions": [{"type": "DRUG", "name": "Example", "otherNames": ["Example alias"],
                               "description": "10 mg orally daily"}],
            "armGroups": [{"type": "EXPERIMENTAL", "label": "Treatment",
                           "interventionNames": ["Drug: Example"], "description": "10 mg orally daily"}],
        },
    }}


class ColetarEstudosTests(unittest.TestCase):
    def test_intervencao_estruturada_exata_seleciona_braco(self):
        resultado = coletor.analisar(estudo(), {"example alias"})
        self.assertEqual(["10 mg"], resultado["doses"])
        self.assertTrue(resultado["intervencaoVerificada"])
        self.assertEqual("NCT12345678", resultado["nct"])

    def test_nao_atribui_braco_por_parte_do_nome_ou_intervencao_diferente(self):
        registro = estudo()
        self.assertIsNone(coletor.analisar(registro, {"exam"}))
        registro["protocolSection"]["armsInterventionsModule"]["armGroups"][0]["interventionNames"] = ["Drug: Other"]
        self.assertIsNone(coletor.analisar(registro, {"example"}))

    def test_intervencao_combinada_ou_desconhecida_nao_recebe_dose(self):
        registro = estudo()
        modulo = registro["protocolSection"]["armsInterventionsModule"]
        modulo["interventions"].append({"type": "DRUG", "name": "Other", "description": "50 mg"})
        modulo["armGroups"][0]["interventionNames"].append("Drug: Other")
        self.assertIsNone(coletor.analisar(registro, {"example"}))
        modulo["armGroups"][0]["interventionNames"] = []
        self.assertIsNone(coletor.analisar(registro, {"example"}))

    def test_tipo_ou_nome_ambiguo_nao_confirma_intervencao(self):
        registro = estudo()
        modulo = registro["protocolSection"]["armsInterventionsModule"]
        modulo["interventions"][0]["type"] = "OTHER"
        self.assertIsNone(coletor.analisar(registro, {"example"}))
        modulo["interventions"][0]["type"] = "DRUG"
        modulo["interventions"].append(copy.deepcopy(modulo["interventions"][0]))
        self.assertIsNone(coletor.analisar(registro, {"example"}))

    def test_falha_ou_resposta_malformada_nao_parece_busca_vazia(self):
        for resposta in (None, coletor.A.FALHA, {}, {"studies": None}):
            with self.subTest(resposta=resposta), patch.object(coletor.A, "get", return_value=resposta):
                with self.assertRaisesRegex(RuntimeError, "ClinicalTrials.gov"):
                    coletor.buscar("example", "phase:1")
        with patch.object(coletor.A, "get", return_value={"studies": []}):
            self.assertEqual([], coletor.buscar("example", "phase:1"))

    def test_coleta_falha_ou_sem_correspondencia_preserva_arquivo_e_indice(self):
        for resultado in (RuntimeError("fonte indisponível"), []):
            with self.subTest(resultado=resultado), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                arquivo = raiz / "example.json"
                indice = raiz / "index.json"
                anterior = '[{"nct":"NCT12345678","doses":["10 mg"]}]'
                arquivo.write_text(anterior, encoding="utf-8")
                indice.write_text('["example","historico"]', encoding="utf-8")
                with patch.object(coletor, "PASTA", raiz), \
                     patch.object(coletor, "salvar_cache"), \
                     patch.object(coletor.A, "catalogo_coletavel", return_value=[("Example", "Fase 2", "example")]), \
                     patch.object(coletor, "coletar_item", side_effect=lambda *args: (_ for _ in ()).throw(resultado)
                                  if isinstance(resultado, Exception) else resultado), \
                     patch.object(coletor.sys, "argv", ["coletar_estudos.py"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    if isinstance(resultado, Exception):
                        with self.assertRaisesRegex(RuntimeError, "dados anteriores preservados"):
                            coletor.main()
                    else:
                        coletor.main()
                self.assertEqual(anterior, arquivo.read_text(encoding="utf-8"))
                self.assertEqual(["example", "historico"], json.loads(indice.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
