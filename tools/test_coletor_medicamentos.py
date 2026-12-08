import contextlib
import io
import json
import pathlib
import tempfile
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

    def test_colisao_de_chaves_nao_escolhe_um_dos_registros(self):
        itens = [("DHEA (prasterona)", "Aprovado", "prasterone"),
                 ("Sulfato de DHEA (DHEA-S)", "Aprovado", "prasterone sulfate"),
                 ("Melanotan I", "Fase 1", "melanotan i"),
                 ("Melanotan II", "Fase 1", "melanotan ii")]
        indice = coletor.indice_catalogo(itens, coletor.chave, False)
        for nome in ("DHEA", "Melanotan I"):
            self.assertEqual((None, True), coletor.correspondencia_catalogo({coletor.chave(nome)}, indice))

    def test_vitaminas_distintas_nao_se_tornam_equivalentes(self):
        itens = [("Vitamina A (retinol)", "Aprovado", "retinol"),
                 ("Vitamina E (tocoferol)", "Aprovado", "alpha-tocopherol")]
        for normalizar in (coletor.chave, coletor.chave_exata):
            with self.subTest(normalizar=normalizar.__name__):
                self.assertNotEqual(normalizar("Vitamin E"), normalizar("Vitamina A (retinol)"))
                indice = coletor.indice_catalogo(itens, normalizar, False)
                self.assertEqual((None, True), coletor.correspondencia_catalogo({normalizar("Vitamin E")}, indice))
                self.assertEqual((None, True), coletor.correspondencia_catalogo({normalizar("Vitamin A")}, indice))
                self.assertEqual((None, True), coletor.correspondencia_catalogo({normalizar("Vitamin E")}, {}))
        self.assertEqual((None, True), coletor.correspondencia_catalogo({coletor.chave("Vitamin E acetate")}, {}))

    def test_coleta_nao_recria_associacao_de_vitamina_e_ao_retinol(self):
        anterior = {"n": "Vitamin E", "e": "Vitamin E", "c": "CHEMBL3989727",
                    "m": ["Aquasol E"], "a": "", "y": None, "v": [], "tipo": "vitamina"}
        catalogo = [("Vitamina A (retinol)", "Aprovado", "retinol"),
                    ("Vitamina E (tocoferol)", "Aprovado", "alpha-tocopherol")]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "js").mkdir()
            (raiz / "dados" / "medicamentos.js").write_text(
                "const MEDICAMENTOS = " + json.dumps({"itens": [anterior], "combos": []}) + ";\n", encoding="utf-8"
            )
            (raiz / "js" / "core.js").write_text(
                coletor.INI + "\nconst MARCAS_AUTO = {};\n" + coletor.FIM, encoding="utf-8"
            )
            novo = {"pref_name": "VITAMIN E", "molecule_chembl_id": anterior["c"]}
            with patch.object(coletor, "RAIZ", raiz), \
                 patch.object(coletor, "catalogo", return_value=coletor.indice_catalogo(catalogo, coletor.chave, False)), \
                 patch.object(coletor, "catalogo_nomes", return_value=coletor.indice_catalogo(catalogo, coletor.chave_exata, True)), \
                 patch.object(coletor, "chembl", return_value=[novo]), \
                 patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-anvisa", "--sem-fda"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                coletor.main()
            dados = json.loads((raiz / "dados" / "medicamentos.js").read_text(encoding="utf-8")
                               [len("const MEDICAMENTOS = "):].rstrip(";\n"))
            self.assertEqual([anterior], dados["itens"])
            self.assertNotIn("Aquasol E", (raiz / "js" / "core.js").read_text(encoding="utf-8"))
            relatorio = json.loads((raiz / "tools" / "novos" / "conflitos-medicamentos.json").read_text(encoding="utf-8"))
            self.assertEqual("CHEMBL3989727", relatorio["candidatos"][0]["chembl"])

    def test_forma_nao_usa_pai_quando_catalogo_e_ambiguo(self):
        indice = {coletor.chave_exata("Testosterone"): None}
        pai = {"n": "Testosterone", "e": "Testosterone", "c": "CHEMBL1"}
        forma = {"n": "Testosterone Cypionate", "e": "Testosterone Cypionate", "c": "CHEMBL2"}
        self.assertIsNone(coletor.forma_relacionada(forma["e"], indice, [pai, forma], forma))
        coletor.relacionar_formas([pai, forma], indice)
        self.assertNotIn("g", forma)

    def test_coleta_preserva_item_e_marcas_anteriores_em_conflito(self):
        anterior = {"n": "Ganirelix", "e": "Ganirelix", "c": "CHEMBL1251", "f": "ganirrelix",
                    "m": ["Marca anterior"], "a": "", "y": None, "v": []}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "js").mkdir()
            (raiz / "dados" / "medicamentos.js").write_text(
                "const MEDICAMENTOS = " + json.dumps({"itens": [anterior], "combos": []}) + ";\n", encoding="utf-8"
            )
            (raiz / "js" / "core.js").write_text(
                coletor.INI + '\nconst MARCAS_AUTO = {"ganirrelix":["Marca anterior"]};\n' + coletor.FIM,
                encoding="utf-8",
            )
            novo = {"pref_name": "GANIRELIX", "molecule_chembl_id": "CHEMBL1251"}
            with patch.object(coletor, "RAIZ", raiz), \
                 patch.object(coletor, "catalogo", return_value={coletor.chave("ganirelix"): None}), \
                 patch.object(coletor, "catalogo_nomes", return_value={}), \
                 patch.object(coletor, "chembl", return_value=[novo]), \
                 patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-anvisa", "--sem-fda"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                coletor.main()
            texto = (raiz / "dados" / "medicamentos.js").read_text(encoding="utf-8")
            dados = json.loads(texto[len("const MEDICAMENTOS = "):].rstrip(";\n"))
            self.assertEqual([anterior], dados["itens"])
            self.assertIn("Marca anterior", (raiz / "js" / "core.js").read_text(encoding="utf-8"))
            relatorio = json.loads((raiz / "tools" / "novos" / "conflitos-medicamentos.json").read_text(encoding="utf-8"))
            self.assertEqual("registro anterior preservado", relatorio["candidatos"][0]["acao"])

    def test_associacao_ambigua_preserva_composicao_anterior(self):
        anterior = {"n": "Ganirelix", "e": "Ganirelix", "c": "CHEMBL1251", "f": "ganirrelix",
                    "m": [], "a": "", "y": None, "v": []}
        combo = ["Associação X", ["ganirrelix", "outro"]]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "js").mkdir()
            (raiz / "dados" / "medicamentos.js").write_text(
                "const MEDICAMENTOS = " + json.dumps({"itens": [anterior], "combos": [combo]}) + ";\n", encoding="utf-8"
            )
            (raiz / "js" / "core.js").write_text(
                coletor.INI + '\nconst MARCAS_AUTO = {};\n' + coletor.FIM, encoding="utf-8"
            )
            mols = [{"pref_name": "GANIRELIX", "molecule_chembl_id": "CHEMBL1251"},
                    {"pref_name": "OUTRO", "molecule_chembl_id": "CHEMBL2", "molecule_type": "Small molecule"}]
            with patch.object(coletor, "RAIZ", raiz), \
                 patch.object(coletor, "catalogo", return_value={coletor.chave("ganirelix"): None}), \
                 patch.object(coletor, "catalogo_nomes", return_value={}), \
                 patch.object(coletor, "chembl", return_value=mols), \
                 patch.object(coletor, "marcas_anvisa", return_value=({}, [("Associação X", ["Ganirelix", "Outro"])])), \
                 patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-fda"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                coletor.main()
            texto = (raiz / "dados" / "medicamentos.js").read_text(encoding="utf-8")
            dados = json.loads(texto[len("const MEDICAMENTOS = "):].rstrip(";\n"))
            self.assertEqual([combo], dados["combos"])
            relatorio = json.loads((raiz / "tools" / "novos" / "conflitos-medicamentos.json").read_text(encoding="utf-8"))
            self.assertIn("associação anterior preservada", [x["acao"] for x in relatorio["candidatos"]])

    def test_colisao_de_formas_preserva_registro_e_permite_demais_atualizacoes(self):
        anterior = {"n": "Saquinavir", "e": "Saquinavir", "c": "CHEMBL114",
                    "m": ["Fortovase"], "a": "J05AE01", "y": 1995, "v": ["oral"]}
        combo = ["Associação X", ["saquinavir", "outro"]]
        mols = [
            {"pref_name": "SAQUINAVIR", "molecule_chembl_id": "CHEMBL114"},
            {"pref_name": "SAQUINAVIR MESYLATE", "molecule_chembl_id": "CHEMBL282042",
             "molecule_synonyms": [{"syn_type": "TRADE_NAME", "molecule_synonym": "Invirase"}]},
            {"pref_name": "OUTRO", "molecule_chembl_id": "CHEMBL3", "molecule_type": "Small molecule"},
        ]
        for lote in (mols, list(reversed(mols))):
            with self.subTest(ordem=lote[0]["pref_name"]), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                (raiz / "dados").mkdir()
                (raiz / "js").mkdir()
                (raiz / "dados" / "medicamentos.js").write_text(
                    "const MEDICAMENTOS = " + json.dumps({"itens": [anterior], "combos": [combo]}) + ";\n", encoding="utf-8"
                )
                (raiz / "js" / "core.js").write_text(
                    coletor.INI + "\nconst MARCAS_AUTO = {};\n" + coletor.FIM, encoding="utf-8"
                )
                with patch.object(coletor, "RAIZ", raiz), \
                     patch.object(coletor, "catalogo", return_value={}), \
                     patch.object(coletor, "catalogo_nomes", return_value={}), \
                     patch.object(coletor, "chembl", return_value=lote), \
                     patch.object(coletor, "marcas_anvisa", return_value=({}, [("Associação X", ["Saquinavir", "Outro"])])), \
                     patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-fda"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    coletor.main()
                dados = json.loads((raiz / "dados" / "medicamentos.js").read_text(encoding="utf-8")
                                   [len("const MEDICAMENTOS = "):].rstrip(";\n"))
                self.assertEqual(anterior, next(i for i in dados["itens"] if i["c"] == "CHEMBL114"))
                self.assertEqual({"CHEMBL114", "CHEMBL3"}, {i["c"] for i in dados["itens"]})
                self.assertEqual([combo], dados["combos"])
                relatorio = json.loads((raiz / "tools" / "novos" / "conflitos-medicamentos.json").read_text(encoding="utf-8"))
                candidatos = {c["chembl"]: c for c in relatorio["candidatos"] if "chembl" in c}
                self.assertEqual({"CHEMBL114", "CHEMBL282042"}, set(candidatos))
                self.assertEqual("candidato pendente", candidatos["CHEMBL282042"]["acao"])
                self.assertEqual(mols[1], candidatos["CHEMBL282042"]["dados_fonte"])
                self.assertIn("associação anterior preservada", [c["acao"] for c in relatorio["candidatos"]])

    def test_colisao_sem_registro_anterior_nao_escolhe_um_candidato(self):
        mols = [{"pref_name": "EXEMPLO", "molecule_chembl_id": "CHEMBL1"},
                {"pref_name": "EXEMPLO", "molecule_chembl_id": "CHEMBL2"},
                {"pref_name": "OUTRO", "molecule_chembl_id": "CHEMBL3", "molecule_type": "Small molecule"}]
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "js").mkdir()
            (raiz / "dados" / "medicamentos.js").write_text(
                'const MEDICAMENTOS = {"itens":[],"combos":[]};\n', encoding="utf-8"
            )
            (raiz / "js" / "core.js").write_text(
                coletor.INI + '\nconst MARCAS_AUTO = {"exemplo":["Marca antiga"]};\n' + coletor.FIM, encoding="utf-8"
            )
            with patch.object(coletor, "RAIZ", raiz), \
                 patch.object(coletor, "catalogo", return_value={coletor.chave("Exemplo"): "exemplo"}), \
                 patch.object(coletor, "catalogo_nomes", return_value={}), \
                 patch.object(coletor, "chembl", return_value=mols), \
                 patch.object(coletor, "marcas_anvisa", return_value=({}, [("Associação X", ["Exemplo", "Outro"])])), \
                 patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-fda"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                coletor.main()
            dados = json.loads((raiz / "dados" / "medicamentos.js").read_text(encoding="utf-8")
                               [len("const MEDICAMENTOS = "):].rstrip(";\n"))
            self.assertEqual(["CHEMBL3"], [item["c"] for item in dados["itens"]])
            self.assertEqual([], dados["combos"])
            relatorio = json.loads((raiz / "tools" / "novos" / "conflitos-medicamentos.json").read_text(encoding="utf-8"))
            candidatos = [c for c in relatorio["candidatos"] if "chembl" in c]
            self.assertEqual({"CHEMBL1", "CHEMBL2"}, {c["chembl"] for c in candidatos})
            self.assertTrue(all(c["acao"] == "candidato pendente" for c in candidatos))
            self.assertIn("associação pendente", [c["acao"] for c in relatorio["candidatos"]])
            self.assertIn('"exemplo":["Marca antiga"]', (raiz / "js" / "core.js").read_text(encoding="utf-8"))

    def test_lote_com_identificador_invalido_nao_altera_dados_anteriores(self):
        casos = (
            ([{"pref_name": "EXEMPLO", "molecule_chembl_id": "CHEMBL1"},
              {"pref_name": "OUTRO", "molecule_chembl_id": "CHEMBL1"}], "duplicado no lote"),
            ([{"pref_name": "EXEMPLO", "molecule_chembl_id": "inválido"}], "ChEMBL inválido"),
        )
        for mols, erro in casos:
            with self.subTest(erro=erro), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                (raiz / "dados").mkdir()
                (raiz / "js").mkdir()
                medicamentos = raiz / "dados" / "medicamentos.js"
                core = raiz / "js" / "core.js"
                anterior = 'const MEDICAMENTOS = {"itens":[],"combos":[]};\n'
                marcas = coletor.INI + '\nconst MARCAS_AUTO = {};\n' + coletor.FIM
                medicamentos.write_text(anterior, encoding="utf-8")
                core.write_text(marcas, encoding="utf-8")
                with patch.object(coletor, "RAIZ", raiz), \
                     patch.object(coletor, "catalogo", return_value={}), \
                     patch.object(coletor, "catalogo_nomes", return_value={}), \
                     patch.object(coletor, "chembl", return_value=mols), \
                     patch.object(coletor.sys, "argv", ["coletar_medicamentos.py", "--sem-anvisa", "--sem-fda"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, erro):
                        coletor.main()
                self.assertEqual(anterior, medicamentos.read_text(encoding="utf-8"))
                self.assertEqual(marcas, core.read_text(encoding="utf-8"))

    def test_base_anterior_com_identificadores_ou_associacoes_duplicados_e_rejeitada(self):
        casos = (
            {"itens": [{"n": "Exemplo", "c": "CHEMBL1"}, {"n": "Outro", "c": "CHEMBL1"}]},
            {"itens": [], "combos": [["Marca", ["a", "b"]], ["marca", ["c", "d"]]]},
        )
        for dados in casos:
            with self.subTest(dados=dados), tempfile.TemporaryDirectory() as pasta:
                raiz = pathlib.Path(pasta)
                (raiz / "dados").mkdir()
                (raiz / "dados" / "medicamentos.js").write_text(
                    "const MEDICAMENTOS = " + json.dumps(dados) + ";\n", encoding="utf-8"
                )
                with patch.object(coletor, "RAIZ", raiz):
                    with self.assertRaisesRegex(ValueError, "coleta anterior preservada"):
                        coletor.dados_anteriores()


if __name__ == "__main__":
    unittest.main()
