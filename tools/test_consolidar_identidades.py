import json
import pathlib
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

from tools import consolidar_identidades as consolidar


class ConsolidacaoAutomaticaTests(unittest.TestCase):
    def setUp(self):
        self.codigo = "CHEMBL1201558"
        self.fonte = f"ChEMBL {self.codigo}"
        self.editorial = {"nome": "Interferon -2b", "fontes": [self.fonte]}
        self.medicamento = {"nome": "Interferon Alfa-2b", "_med": "biologico", "fontes": [self.fonte]}
        self.dados = {"P": [self.editorial, self.medicamento]}
        self.med = {"n": "Interferon Alfa-2b", "e": "Interferon Alfa-2B", "c": self.codigo, "b": 1}
        self.historicos = {"Interferon -2b": {self.codigo}}
        self.molecula = {
            "molecule_chembl_id": self.codigo, "molecule_type": "Protein",
            "molecule_hierarchy": {k: self.codigo for k in ("molecule_chembl_id", "parent_chembl_id", "active_chembl_id")},
            "molecule_synonyms": [{"molecule_synonym": "Interferon alfa-2b", "syn_type": "INN"}],
        }

    def pares(self):
        return consolidar.selecionar_pares(self.dados, [self.med], self.historicos)

    def consultar(self, _):
        return self.molecula, "a" * 64

    def test_confirma_somente_com_origem_e_nome_oficial(self):
        grupos = consolidar.confirmar_pares(self.pares(), self.consultar)
        self.assertEqual(1, len(grupos))
        self.assertEqual(["interferon-2b", "interferon-alfa-2b"], grupos[0]["membros"])
        self.assertEqual(self.codigo, grupos[0]["chembl"])
        self.assertEqual("a" * 64, grupos[0]["sha256_resposta"])
        self.molecula["molecule_synonyms"][0]["syn_type"] = "TRADE_NAME"
        self.assertEqual([], consolidar.confirmar_pares(self.pares(), self.consultar))
        self.molecula["molecule_synonyms"][0]["syn_type"] = "INN"
        self.molecula["molecule_hierarchy"]["parent_chembl_id"] = "CHEMBL1"
        self.assertEqual([], consolidar.confirmar_pares(self.pares(), self.consultar))

    def test_formas_associacoes_e_origem_ambigua_ficam_separadas(self):
        for campo, valor in (("_forma", {"original": "sal"}), ("combo", ["outro"]),
                             ("_coletaAmbigua", True), ("_identidadeConfirmada", "outro")):
            with self.subTest(campo=campo):
                self.medicamento[campo] = valor
                self.assertEqual({}, self.pares())
                del self.medicamento[campo]
        self.med["e"] = "Interferon alfa-2b acetate"
        self.assertEqual({}, self.pares())
        self.med["e"] = "Interferon Alfa-2B"
        self.historicos["Interferon -2b"].add("CHEMBL123")
        self.assertEqual({}, self.pares())

    def test_resposta_invalida_ou_conflito_nao_produz_grupo(self):
        self.molecula["molecule_chembl_id"] = "CHEMBL123"
        with self.assertRaisesRegex(ValueError, "incompatível"):
            consolidar.confirmar_pares(self.pares(), self.consultar)
        self.assertEqual({}, consolidar.selecionar_pares(self.dados, [self.med, self.med], self.historicos))

    def test_gravacao_e_desativacao_preservam_restante_do_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = pathlib.Path(pasta) / "core.js"
            original = b'antes\r\nconst IDENTIDADES_AUTO = [];\r\ndepois\r\n'
            arquivo.write_bytes(original)
            grupos = consolidar.confirmar_pares(self.pares(), self.consultar)
            consolidar.escrever_grupos(arquivo, grupos)
            conteudo = arquivo.read_bytes()
            self.assertTrue(conteudo.startswith(b'antes\r\nconst IDENTIDADES_AUTO = ['))
            self.assertTrue(conteudo.endswith(b'];\r\ndepois\r\n'))
            grupo = json.loads(consolidar.MARCADOR.search(conteudo).group(1))[0]
            self.assertEqual(self.codigo, grupo["chembl"])
            consolidar.escrever_grupos(arquivo, [])
            self.assertEqual(original, arquivo.read_bytes())

    def test_falha_na_fonte_preserva_consolidacao_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "dados" / "medicamentos.js").write_text(
                "const MEDICAMENTOS = " + json.dumps({"itens": [self.med]}) + ";", encoding="utf-8"
            )
            core = raiz / "core.js"
            original = b'const IDENTIDADES_AUTO = [{"grupo":"anterior"}];\n'
            core.write_bytes(original)
            with patch.object(consolidar, "RAIZ", raiz), patch.object(consolidar, "CORE", core), \
                    patch.object(consolidar.mesclar_novos, "carregar_catalogo_atual", return_value=self.dados), \
                    patch.object(consolidar, "candidatos_historicos", return_value=self.historicos), \
                    patch.object(consolidar, "consultar_chembl", side_effect=urllib.error.URLError("indisponível")), \
                    patch.object(consolidar.argparse.ArgumentParser, "parse_args") as argumentos:
                argumentos.return_value.desativar = False
                with self.assertRaises(urllib.error.URLError):
                    consolidar.main()
            self.assertEqual(original, core.read_bytes())


if __name__ == "__main__":
    unittest.main()
