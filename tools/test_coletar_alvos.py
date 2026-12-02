import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
from unittest.mock import patch

from tools import coletar_alvos


class ColetaDeAlvos(unittest.TestCase):
    def test_falha_de_rede_nao_parece_resposta_vazia(self):
        with patch.object(coletar_alvos.urllib.request, "urlopen", side_effect=urllib.error.URLError("indisponível")), \
             patch.object(coletar_alvos.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "Falha ao consultar"):
                coletar_alvos.pedir("https://example.test/consulta")

    def test_lotes_avancam_e_retentam_falhas_sem_apagar_dados(self):
        catalogo = [(nome, "Aprovado", nome) for nome in ("Aaa", "Bbb", "Ccc", "Ddd")]
        chamadas = []

        def consultar(nome, termo):
            chamadas.append(nome)
            if nome == "Aaa" and chamadas.count(nome) == 1:
                raise RuntimeError("fonte indisponível")
            return {"alvos": [{"nome": nome}]}

        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "aaa.json").write_text('{"anterior":true}', encoding="utf-8")
            (raiz / "index.json").write_text('["aaa"]', encoding="utf-8")
            with patch.object(coletar_alvos, "PASTA", raiz), \
                 patch.object(coletar_alvos.A, "catalogo", return_value=catalogo), \
                 patch.object(coletar_alvos, "coletar_item", side_effect=consultar), \
                 patch.object(coletar_alvos.E, "salvar_cache"), \
                 patch.object(coletar_alvos.sys, "argv", ["coletar_alvos.py", "--incremental", "--limite", "2"]):
                coletar_alvos.main()
                estado = json.loads((raiz / "consultas.json").read_text(encoding="utf-8"))
                self.assertEqual("falha", estado["itens"]["aaa"]["situacao"])
                self.assertEqual({"anterior": True}, json.loads((raiz / "aaa.json").read_text(encoding="utf-8")))
                self.assertEqual(["aaa", "bbb"], json.loads((raiz / "index.json").read_text(encoding="utf-8")))
                coletar_alvos.main()
                estado = json.loads((raiz / "consultas.json").read_text(encoding="utf-8"))
                self.assertEqual("encontrado", estado["itens"]["aaa"]["situacao"])
                self.assertEqual("encontrado", estado["itens"]["ccc"]["situacao"])
                self.assertNotIn("ddd", estado["itens"])
                coletar_alvos.main()
                self.assertIn("Ddd", chamadas)

    def test_interrupcao_preserva_progresso_ja_concluido(self):
        salvo = threading.Event()
        catalogo = [(nome, "Aprovado", nome) for nome in ("Aaa", "Bbb")]
        gravar = coletar_alvos.gravar_json

        def consultar(nome, termo):
            if nome == "Bbb":
                if not salvo.wait(5):
                    raise RuntimeError("O primeiro item não foi salvo")
                raise SystemExit("interrompido")
            return {"alvos": [{"nome": nome}]}

        def gravar_e_sinalizar(arquivo, dados):
            gravar(arquivo, dados)
            if arquivo.name == "consultas.json":
                salvo.set()

        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            with patch.object(coletar_alvos, "PASTA", raiz), \
                 patch.object(coletar_alvos.A, "catalogo", return_value=catalogo), \
                 patch.object(coletar_alvos, "coletar_item", side_effect=consultar), \
                 patch.object(coletar_alvos, "gravar_json", side_effect=gravar_e_sinalizar), \
                 patch.object(coletar_alvos.sys, "argv", ["coletar_alvos.py", "--incremental", "--limite", "2"]):
                with self.assertRaises(SystemExit):
                    coletar_alvos.main()
            self.assertEqual(["aaa"], json.loads((raiz / "index.json").read_text(encoding="utf-8")))
            estado = json.loads((raiz / "consultas.json").read_text(encoding="utf-8"))
            self.assertEqual("encontrado", estado["itens"]["aaa"]["situacao"])
            self.assertNotIn("bbb", estado["itens"])


if __name__ == "__main__":
    unittest.main()
