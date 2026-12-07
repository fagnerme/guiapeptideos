import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import auto_fichas, faltam_chembl, mesclar_novos


class IdentidadeImportacao(unittest.TestCase):
    def test_coleta_detecta_sinonimos_do_mesmo_lote_e_preserva_todos(self):
        def molecula(nome, sinonimos):
            return {
                "pref_name": nome, "molecule_chembl_id": nome, "max_phase": 2,
                "molecule_synonyms": [{"molecule_synonym": s} for s in sinonimos],
                "biotherapeutic": {"biocomponents": [{"sequence": "ABC"}]},
            }

        sinonimos = ["alias%d" % i for i in range(7)] + ["CODE-123"]
        dados = {"molecules": [
            molecula("Nome A", sinonimos),
            molecula("Nome B", ["code 123"]),
            molecula("Outro", []),
        ], "page_meta": {"next": None}}
        with tempfile.TemporaryDirectory() as tmp:
            saida = Path(tmp) / "faltam.json"
            with patch.object(faltam_chembl, "OUT", saida), \
                 patch.object(faltam_chembl, "chaves_catalogo", return_value=set()), \
                 patch.object(faltam_chembl, "get", return_value=dados):
                faltam_chembl.main()
            itens = json.loads(saida.read_text(encoding="utf-8"))
        self.assertEqual(["Nome A", "Outro"], [x["nome"] for x in itens])
        self.assertEqual(sinonimos, itens[0]["sinonimos"])

    def test_ficha_automatica_preserva_sinonimos_para_mesclagem(self):
        item = {"nome": "Teste", "fase": 2, "chembl": "CHEMBL1", "sinonimos": ["CODE-123"]}
        ficha = auto_fichas.ficha(item, {}, [], [])
        self.assertEqual(["CODE-123"], ficha["sinonimos"])

    def test_sinonimos_publicados_sao_reconhecidos_em_coletas_futuras(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "dados").mkdir()
            (raiz / "js").mkdir()
            (raiz / "dados" / "data-extra.js").write_text(
                'Object.assign(SINONIMOS_AUTO, {"teste": ["XYZ-ALIAS-987"]});\n', encoding="utf-8"
            )
            (raiz / "js" / "core.js").write_text("", encoding="utf-8")
            with patch.object(faltam_chembl, "RAIZ", raiz):
                chaves = faltam_chembl.chaves_catalogo()
        self.assertIn(faltam_chembl.stem("XYZ ALIAS 987"), chaves)

    def test_mesclagem_compara_catalogo_e_sinonimos_do_lote(self):
        def item(nome, sinonimos=()):
            return {
                "nome": nome, "sinonimos": list(sinonimos), "categoria": "Metabolismo",
                "fase": "Fase 2", "familia": "teste", "status": "s", "mecanismo": "m",
                "evidencia": "e", "riscos": "r", "fontes": [], "oque": "o",
                "beneficios": "b", "det": {"oque": "o", "age": [], "hist": "h",
                                           "estudos": "e", "evitar": "v"},
            }

        arquivos = {
            "data.js": 'P("CBL-514", "Metabolismo");\n',
            "data-extra.js": 'Object.assign(SINONIMOS_AUTO, {"existente": ["ALIAS-ANTIGO"]});\n'
                             '\nPEPTIDES.forEach(p => {\n  const e = EXTRA[p.nome];\n',
            "data-detalhes.js": "", "data-vias.js": "", "data-farmaco.js": "",
            "data-timeline.js": "", "data-alvos.js": "",
            "data-mecanismos.js": 'id: "teste", peptideos: []',
            "core.js": 'const TERMO_EN = {\n"CBL-514": "identificador ingles"\n};',
        }
        novos = [
            item("CBL 514"), item("Outra designacao", ["CBL514"]),
            item("ALIAS ANTIGO"), item("Identificador ingles"),
            item("Novo A", ["COD-12"]), item("Novo B", ["COD 12"]),
            item("CJC-1295 com DAC"), item("CJC-1295 sem DAC"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            diretorio = Path(tmp)
            (diretorio / "novos_teste.py").write_text("NOVOS = " + repr(novos), encoding="utf-8")
            with patch.object(mesclar_novos, "NOVOS", diretorio), \
                 patch.object(mesclar_novos, "MARC", diretorio / "marc.json"), \
                 patch.object(mesclar_novos, "ler", side_effect=lambda n: arquivos[n]), \
                 patch.object(mesclar_novos, "gravar", side_effect=lambda n, t: arquivos.__setitem__(n, t)):
                mesclar_novos.main()
        self.assertNotIn('P("CBL 514"', arquivos["data.js"])
        self.assertNotIn('P("Outra designacao"', arquivos["data.js"])
        self.assertNotIn('P("ALIAS ANTIGO"', arquivos["data.js"])
        self.assertNotIn('P("Identificador ingles"', arquivos["data.js"])
        self.assertIn('P("Novo A"', arquivos["data.js"])
        self.assertNotIn('P("Novo B"', arquivos["data.js"])
        self.assertIn('P("CJC-1295 com DAC"', arquivos["data.js"])
        self.assertIn('P("CJC-1295 sem DAC"', arquivos["data.js"])
        self.assertIn('"novo-a": ["COD-12"]', arquivos["data-extra.js"])
        self.assertNotIn('"novo-b":', arquivos["data-extra.js"])


if __name__ == "__main__":
    unittest.main()
