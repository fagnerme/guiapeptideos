import unittest
import urllib.error
from unittest.mock import patch

from tools import coletar_medicamentos as coletor


class ColetorMedicamentos(unittest.TestCase):
    def test_falha_de_rede_nao_parece_resposta_vazia(self):
        with patch.object(coletor.urllib.request, "urlopen", side_effect=urllib.error.URLError("indisponível")) as abrir:
            with patch.object(coletor.time, "sleep"):
                with self.assertRaises(urllib.error.URLError):
                    coletor.get("https://example.invalid", tent=2)
        self.assertEqual(2, abrir.call_count)

    def test_chembl_rejeita_resposta_incompleta(self):
        with patch.object(coletor, "get", return_value={"page_meta": {}}):
            with self.assertRaises(ValueError):
                coletor.chembl()

    def test_fda_para_no_total_sem_requisicao_adicional(self):
        resposta = {"meta": {"results": {"total": 1}}, "results": [
            {"products": [{"brand_name": "Exemplo", "active_ingredients": [{"name": "A"}, {"name": "B"}]}]}
        ]}
        with patch.object(coletor, "get", return_value=resposta) as buscar:
            self.assertEqual([("Exemplo", ["A", "B"])], coletor.fda_combos())
        self.assertEqual(1, buscar.call_count)

    def test_fda_rejeita_resposta_incompleta(self):
        with patch.object(coletor, "get", return_value={"results": []}):
            with self.assertRaises(ValueError):
                coletor.fda_combos()

    def test_formas_relacionadas_exigem_ativo_base_exato_no_catalogo(self):
        catalogo = {
            coletor.chave_exata("Testosterona"): {"id": "testosterona", "nome": "Testosterona"},
            coletor.chave_exata("Estradiol"): {"id": "estradiol", "nome": "Estradiol"},
        }

        testosterona = coletor.forma_relacionada("Testosterone Cypionate", catalogo)
        estradiol = coletor.forma_relacionada("Estradiol Cypionate", catalogo)

        self.assertEqual("testosterona", testosterona["g"])
        self.assertEqual("Cipionato de Testosterona", testosterona["pn"])
        self.assertEqual("éster", testosterona["ft"])
        self.assertEqual("estradiol", estradiol["g"])
        self.assertIsNone(coletor.forma_relacionada("Unmapped Cypionate", catalogo))
        self.assertIsNone(coletor.forma_relacionada("Testosterone", catalogo))

    def test_forma_pode_usar_pai_chembl_exato_sem_ficha_curada(self):
        pai = {"n": "Nandrolona", "e": "Nandrolone", "c": "CHEMBL-PARENT"}
        forma = {"n": "Nandrolone Phenpropionate", "e": "Nandrolone Phenpropionate", "c": "CHEMBL-FORM"}

        relacao = coletor.forma_relacionada(forma["e"], {}, [pai, forma], forma)
        ambigua = coletor.forma_relacionada(forma["e"], {}, [pai, dict(pai, c="CHEMBL-OTHER"), forma], forma)

        self.assertEqual("nandrolona", relacao["g"])
        self.assertEqual("Fenpropionato de Nandrolona", relacao["pn"])
        self.assertIsNone(ambigua)


if __name__ == "__main__":
    unittest.main()
