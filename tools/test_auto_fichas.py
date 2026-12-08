import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import auto_fichas, atualizar_chembl, faltam_chembl


class FichasChemblTests(unittest.TestCase):
    def test_fase_clinica_nao_e_afirmacao_de_ausencia_de_aprovacao(self):
        candidato = {"fase": 2, "nome": "EXAMPLE", "chembl": "CHEMBL123"}
        ficha = auto_fichas.ficha(candidato, {}, [], [])
        self.assertEqual("Fase 2", ficha["fase"])
        self.assertIn("não confirma aprovação", ficha["status"])
        self.assertNotIn("não aprovado", ficha["status"])

    def test_ficha_historica_preserva_fase_com_limites_da_fonte(self):
        arquivo = pathlib.Path(__file__).resolve().parent.parent / "dados" / "data.js"
        linha = next(l for l in arquivo.read_text(encoding="utf-8").splitlines() if l.startswith('P("Intermedine",'))
        campos = json.loads("[" + linha[2:-2] + "]")
        self.assertEqual("Fase 2", campos[2])
        self.assertIn("não confirma aprovação", campos[3])
        self.assertNotIn("não aprovado", campos[3])

    def test_geracao_preserva_lotes_anteriores_inclusive_incrementais(self):
        candidato = {"fase": 2, "nome": "EXAMPLE", "chembl": "CHEMBL123"}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "_chembl_pep.json").write_text(json.dumps([candidato]), encoding="utf-8")
            anterior = raiz / "novos_auto_1.py"
            incremental = raiz / "novos_auto_inc_20261207.py"
            anterior.write_text("NOVOS = ['anterior']\n", encoding="utf-8")
            incremental.write_text("NOVOS = ['pendente']\n", encoding="utf-8")
            with patch.object(auto_fichas, "NOVOS", raiz), \
                 patch.object(auto_fichas.sys, "argv", ["auto_fichas.py"]), \
                 patch.object(auto_fichas, "uma", return_value=(candidato, {}, [], [])):
                auto_fichas.main()
            self.assertEqual("NOVOS = ['anterior']\n", anterior.read_text(encoding="utf-8"))
            self.assertEqual("NOVOS = ['pendente']\n", incremental.read_text(encoding="utf-8"))
            gerado = raiz / "novos_auto_1_2.py"
            self.assertIn("Example", gerado.read_text(encoding="utf-8"))

    def test_busca_preserva_formas_e_sinaliza_correspondencias_ambiguas(self):
        resposta = {"page_meta": {"next": None}, "molecules": [
            {"pref_name": "EXAMPLE SULFATE", "molecule_chembl_id": "CHEMBL1", "molecule_synonyms": []},
            {"pref_name": "OTHER HYDROCHLORIDE", "molecule_chembl_id": "CHEMBL2", "max_phase": 2,
             "molecule_synonyms": [{"molecule_synonym": f"Alias {i}"} for i in range(8)]},
        ]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            saida = raiz / "faltam.json"
            conflitos = raiz / "conflitos.json"
            with patch.object(faltam_chembl, "OUT", saida), \
                 patch.object(faltam_chembl, "CONFLITOS", conflitos), \
                 patch.object(faltam_chembl, "chaves_catalogo", return_value={faltam_chembl.stem("EXAMPLE")}), \
                 patch.object(faltam_chembl, "get", return_value=resposta):
                faltam_chembl.main()
            pendentes = json.loads(conflitos.read_text(encoding="utf-8"))["candidatos"]
            candidatos = json.loads(saida.read_text(encoding="utf-8"))
            self.assertEqual("EXAMPLE SULFATE", pendentes[0]["nome"])
            self.assertEqual("CHEMBL1", pendentes[0]["chembl"])
            self.assertEqual("OTHER HYDROCHLORIDE", candidatos[0]["nome"])
            self.assertEqual(8, len(candidatos[0]["sinonimos"]))
            ficha = auto_fichas.ficha(candidatos[0], {}, [], [])
            self.assertEqual(candidatos[0]["sinonimos"], ficha["sinonimos"])

    def test_identificador_repetido_nao_substitui_relatorios_anteriores(self):
        resposta = {"page_meta": {"next": None}, "molecules": [
            {"pref_name": "FIRST", "molecule_chembl_id": "CHEMBL1"},
            {"pref_name": "SECOND", "molecule_chembl_id": "CHEMBL1"},
        ]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            saida = raiz / "faltam.json"
            conflitos = raiz / "conflitos.json"
            saida.write_text("anterior", encoding="utf-8")
            conflitos.write_text("pendentes anteriores", encoding="utf-8")
            with patch.object(faltam_chembl, "OUT", saida), \
                 patch.object(faltam_chembl, "CONFLITOS", conflitos), \
                 patch.object(faltam_chembl, "chaves_catalogo", return_value=set()), \
                 patch.object(faltam_chembl, "get", return_value=resposta):
                with self.assertRaisesRegex(ValueError, "duplicado"):
                    faltam_chembl.main()
            self.assertEqual("anterior", saida.read_text(encoding="utf-8"))
            self.assertEqual("pendentes anteriores", conflitos.read_text(encoding="utf-8"))

    def test_nomes_iguais_com_identificadores_diferentes_nao_sao_descartados(self):
        resposta = {"page_meta": {"next": None}, "molecules": [
            {"pref_name": "EXAMPLE", "molecule_chembl_id": "CHEMBL1"},
            {"pref_name": "EXAMPLE", "molecule_chembl_id": "CHEMBL2"},
        ]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            saida = raiz / "faltam.json"
            with patch.object(faltam_chembl, "OUT", saida), \
                 patch.object(faltam_chembl, "CONFLITOS", raiz / "conflitos.json"), \
                 patch.object(faltam_chembl, "chaves_catalogo", return_value=set()), \
                 patch.object(faltam_chembl, "get", return_value=resposta):
                faltam_chembl.main()
            candidatos = json.loads(saida.read_text(encoding="utf-8"))
            self.assertEqual(["CHEMBL1", "CHEMBL2"], [c["chembl"] for c in candidatos])

    def test_busca_incompleta_preserva_relatorios_anteriores(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            saida = raiz / "faltam.json"
            conflitos = raiz / "conflitos.json"
            saida.write_text("anterior", encoding="utf-8")
            conflitos.write_text("pendentes anteriores", encoding="utf-8")
            with patch.object(faltam_chembl, "OUT", saida), \
                 patch.object(faltam_chembl, "CONFLITOS", conflitos), \
                 patch.object(faltam_chembl, "chaves_catalogo", return_value=set()), \
                 patch.object(faltam_chembl, "get", return_value={}):
                with self.assertRaisesRegex(RuntimeError, "incompleta"):
                    faltam_chembl.main()
            self.assertEqual("anterior", saida.read_text(encoding="utf-8"))
            self.assertEqual("pendentes anteriores", conflitos.read_text(encoding="utf-8"))

    def test_importacao_chembl_com_falha_preserva_lotes_e_restaura_catalogo(self):
        candidato = {"fase": 2, "nome": "EXAMPLE", "chembl": "CHEMBL123", "tam": 5}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            ferramentas = raiz / "tools"
            novos = ferramentas / "novos"
            novos.mkdir(parents=True)
            (raiz / "dados").mkdir()
            catalogo = raiz / "dados" / "data.js"
            catalogo.write_text("catalogo anterior", encoding="utf-8")
            marcador = novos / "_mesclados.json"
            marcador.write_text('["anterior"]', encoding="utf-8")
            lote = novos / "novos_auto_inc_20261207.py"
            lote.write_text("lote anterior", encoding="utf-8")
            (novos / "_chembl_faltam.json").write_text(json.dumps([candidato]), encoding="utf-8")

            def mesclar(*args, **kwargs):
                catalogo.write_text("catalogo alterado", encoding="utf-8")
                marcador.write_text('["alterado"]', encoding="utf-8")
                return SimpleNamespace(returncode=1, stdout="erro")

            with patch.object(atualizar_chembl, "RAIZ", raiz), \
                 patch.object(atualizar_chembl, "TOOLS", ferramentas), \
                 patch.object(atualizar_chembl, "NOVOS", novos), \
                 patch.object(atualizar_chembl, "ARQ", ["dados/data.js"]), \
                 patch.object(atualizar_chembl.sys, "argv", ["atualizar_chembl.py"]), \
                 patch.object(atualizar_chembl.time, "strftime", return_value="20261207"), \
                 patch.object(atualizar_chembl.faltam_chembl, "main"), \
                 patch.object(atualizar_chembl, "contar", side_effect=[1, 2]), \
                 patch.object(atualizar_chembl.auto_fichas, "uma", return_value=(candidato, {}, [], [])), \
                 patch.object(atualizar_chembl.subprocess, "run", side_effect=mesclar):
                rc = atualizar_chembl.main()
            self.assertEqual(1, rc)
            self.assertEqual("catalogo anterior", catalogo.read_text(encoding="utf-8"))
            self.assertEqual(["anterior"], json.loads(marcador.read_text(encoding="utf-8")))
            self.assertEqual("lote anterior", lote.read_text(encoding="utf-8"))
            self.assertIn("Example", (novos / "novos_auto_inc_20261207_2.py").read_text(encoding="utf-8"))

    def test_limite_chembl_preserva_candidatos_com_indicio_compartilhado(self):
        candidatos = [
            {"fase": 2, "nome": "FIRST", "chembl": "CHEMBL1", "tam": 5, "sinonimos": ["Alias"]},
            {"fase": 2, "nome": "SECOND", "chembl": "CHEMBL2", "tam": 5, "sinonimos": ["Alias"]},
            {"fase": 2, "nome": "OTHER", "chembl": "CHEMBL3", "tam": 5},
        ]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "_chembl_faltam.json").write_text(json.dumps(candidatos), encoding="utf-8")
            saida = io.StringIO()
            with patch.object(atualizar_chembl, "NOVOS", raiz), \
                 patch.object(atualizar_chembl.sys, "argv",
                              ["atualizar_chembl.py", "--simular", "--limite", "1"]), \
                 patch.object(atualizar_chembl.faltam_chembl, "main"), \
                 contextlib.redirect_stdout(saida):
                self.assertEqual(0, atualizar_chembl.main())
            self.assertIn("candidatos novos: 2", saida.getvalue())
            self.assertIn("FIRST", saida.getvalue())
            self.assertIn("SECOND", saida.getvalue())
            self.assertNotIn("OTHER", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
