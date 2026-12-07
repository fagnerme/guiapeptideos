import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from tools import coletar_sinonimos as coleta


class ColetarSinonimos(unittest.TestCase):
    def test_encontra_identidade_exata_sem_importar_marcas(self):
        dados = {"page_meta": {"total_count": 1}, "molecules": [{
            "molecule_chembl_id": "CHEMBL1", "molecule_synonyms": [
                {"syn_type": "INN", "molecule_synonym": "Semaglutide"},
                {"syn_type": "RESEARCH_CODE", "molecule_synonym": "NN-9535"},
                {"syn_type": "TRADE_NAME", "molecule_synonym": "Marca"},
            ],
        }]}
        with patch.object(coleta.coletar_alvos, "pedir", return_value=dados):
            resultado = coleta.consulta(("Semaglutida", "Aprovado", "semaglutide"))
        self.assertEqual({"situacao": "encontrado", "chembl": "CHEMBL1",
                          "sinonimos": ["NN-9535", "Semaglutide"]}, resultado)

    def test_conflito_de_registros_e_nomes_compostos_sao_ambiguos(self):
        with patch.object(coleta.coletar_alvos, "pedir",
                          return_value={"page_meta": {"total_count": 2}, "molecules": [{}, {}]}):
            self.assertEqual("ambiguo", coleta.consulta(("A", "Fase 2", "codigo"))["situacao"])
        with patch.object(coleta.coletar_alvos, "pedir") as pedir:
            self.assertEqual("ambiguo", coleta.consulta(("A / B", "Fase 2", "codigo"))["situacao"])
            pedir.assert_not_called()

    def test_resposta_incompleta_nao_parece_consulta_sem_resultado(self):
        with patch.object(coleta.coletar_alvos, "pedir", return_value={}):
            with self.assertRaises(ValueError):
                coleta.consulta(("Semaglutida", "Aprovado", "semaglutide"))

    def test_alias_e_identidade_em_comum_nao_sao_publicados(self):
        itens = [("Primeiro", "", "first"), ("Segundo", "", "second"), ("Terceiro", "", "third")]
        registros = {
            "primeiro": {"situacao": "encontrado", "chembl": "ID1", "sinonimos": ["CODE-1", "SECOND"]},
            "segundo": {"situacao": "encontrado", "chembl": "ID2", "sinonimos": ["CODE 1", "VALIDO"]},
            "terceiro": {"situacao": "encontrado", "chembl": "ID3", "sinonimos": ["OUTRO"]},
        }
        self.assertEqual({"segundo": ["VALIDO"], "terceiro": ["OUTRO"]},
                         coleta.publicaveis(itens, registros))
        registros["terceiro"]["chembl"] = "ID2"
        self.assertEqual({}, coleta.publicaveis(itens, registros))

    def test_termo_compartilhado_nao_atribui_outros_sinonimos(self):
        itens = [("Primeiro", "", "compartilhado"), ("Segundo", "", "compartilhado")]
        registros = {"primeiro": {"situacao": "encontrado", "chembl": "ID1", "sinonimos": ["CODE-1"]}}
        self.assertEqual({}, coleta.publicaveis(itens, registros))

    def test_publicacao_idempotente_preserva_sinonimos_existentes(self):
        itens = [("Primeiro", "", "first")]
        registros = {"primeiro": {"situacao": "encontrado", "chembl": "ID1", "sinonimos": ["CODE-1"]}}
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "data-extra.js"
            original = 'var SINONIMOS_AUTO = {};\nObject.assign(SINONIMOS_AUTO, {"primeiro": ["ANTERIOR"]});\n'
            caminho.write_text(original, encoding="utf-8")
            with patch.object(coleta, "EXTRA", caminho):
                coleta.publicar(registros, itens)
                primeira = caminho.read_text(encoding="utf-8")
                coleta.publicar(registros, itens)
                self.assertEqual(primeira, caminho.read_text(encoding="utf-8"))
                self.assertTrue(primeira.startswith(original))
                self.assertIn('"primeiro": ["ANTERIOR", "CODE-1"]', primeira)

    def test_alias_anterior_de_outra_ficha_nao_e_associado_novamente(self):
        itens = [("Primeiro", "", "first"), ("Segundo", "", "second")]
        registros = {"primeiro": {"situacao": "encontrado", "chembl": "ID1", "sinonimos": ["CODE-1", "VALIDO"]}}
        self.assertEqual({"primeiro": ["VALIDO"]},
                         coleta.publicaveis(itens, registros, {"segundo": ["CODE 1"]}))

    def test_falha_na_reconsulta_preserva_registro_anterior(self):
        itens = [("Primeiro", "", "first")]
        registros = {"primeiro": {"situacao": "encontrado", "chembl": "ID1", "sinonimos": ["CODE-1"]}}
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "data-extra.js"
            estado = Path(pasta) / "estado.json"
            caminho.write_text("var SINONIMOS_AUTO = {};\n", encoding="utf-8")
            estado.write_text(json.dumps({"itens": registros}), encoding="utf-8")
            with patch.object(coleta, "EXTRA", caminho), patch.object(coleta, "ESTADO", estado), \
                 patch.object(coleta.atualizar, "catalogo", return_value=itens), \
                 patch.object(coleta.atualizar, "catalogo_coletavel", return_value=itens), \
                 patch.object(coleta.coletar_alvos, "pedir", side_effect=RuntimeError("rede")), \
                 patch("sys.argv", ["coletar_sinonimos.py", "--reconsultar"]):
                coleta.main()
            self.assertEqual(registros, json.loads(estado.read_text(encoding="utf-8"))["itens"])
            self.assertIn("CODE-1", caminho.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
