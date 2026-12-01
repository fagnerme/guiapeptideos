import pathlib
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

from tools import coletar_bulas as coletor


class ColetorBulas(unittest.TestCase):
    def test_busca_vazia_e_falha_sao_distintas(self):
        with patch.object(coletor, "baixar", return_value=b'{"data": []}'):
            self.assertEqual([], coletor.candidatos("exemplo"))
        with patch.object(coletor, "baixar", return_value=b'{"erro": "indisponivel"}'):
            with self.assertRaises(ValueError):
                coletor.candidatos("exemplo")
        with patch.object(coletor.urllib.request, "urlopen", side_effect=urllib.error.URLError("indisponível")):
            with patch.object(coletor.time, "sleep"):
                with self.assertRaises(urllib.error.URLError):
                    coletor.baixar("https://example.invalid")

    def test_falha_nao_atualiza_indices_de_bulas(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta)
            with patch.object(coletor, "PASTA", caminho), \
                 patch.object(coletor.sys, "argv", ["coletar_bulas.py"]), \
                 patch.object(coletor.A, "catalogo", return_value=[("Exemplo", "Aprovado", "exemplo")]), \
                 patch.object(coletor, "medicamentos_promovidos", return_value=[]), \
                 patch.object(coletor, "coletar_item", side_effect=urllib.error.URLError("indisponível")):
                with self.assertRaises(RuntimeError):
                    coletor.main()
            self.assertFalse((caminho / "index.json").exists())
            self.assertFalse((caminho / "sem-bula.json").exists())


if __name__ == "__main__":
    unittest.main()
