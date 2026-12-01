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


if __name__ == "__main__":
    unittest.main()
