import contextlib
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import mesclar_novos as mesclar


class IdentidadeTests(unittest.TestCase):
    def test_planejamento_inventaria_sem_alterar_as_fichas(self):
        catalogo = {"P": [
            {"nome": "Ativo A", "fontes": ["fonte A"], "riscos": "A"},
            {"nome": "Ativo B", "fontes": ["fonte B"], "riscos": "B"},
        ]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            arquivo = raiz / "dados" / "data.js"
            conteudo = 'referencia("Ativo A");\n'
            arquivo.write_text(conteudo, encoding="utf-8")
            (raiz / "fichas").mkdir()
            imagem = raiz / "fichas" / "ativo-b.png"
            imagem.write_bytes(b"imagem")

            plano = mesclar.planejar_consolidacao(catalogo, "ativo-a", "ativo-b", raiz)

            self.assertEqual(["fonte B"], plano["registros"]["ativo-b"]["fontes"])
            self.assertIn("riscos", plano["campos_diferentes"])
            referencias = {r["arquivo"]: r for r in plano["arquivos_com_indicios"]}
            self.assertEqual(hashlib.sha256(arquivo.read_bytes()).hexdigest(),
                             referencias[str(arquivo.relative_to(raiz))]["sha256"])
            self.assertTrue(referencias[str(imagem.relative_to(raiz))]["nome_corresponde"])
            self.assertEqual(conteudo, arquivo.read_text(encoding="utf-8"))
            self.assertIn("nenhuma ficha foi alterada", plano["limitacoes"][0])

    def test_planejamento_rejeita_identificadores_invalidos_ausentes_ou_ambiguos(self):
        catalogo = {"P": [{"nome": "Ativo A"}, {"nome": "Ativo-A"}, {"nome": "Ativo B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            for principal, outro in (("ativo-a", "ativo-b"), ("ativo-b", "inexistente"),
                                      ("ativo-b", "ativo-b"), ("../dados", "ativo-b")):
                with self.subTest(principal=principal, outro=outro):
                    with self.assertRaises(ValueError):
                        mesclar.planejar_consolidacao(catalogo, principal, outro, raiz)

    def test_planejamento_nao_sobrescreve_relatorio_existente(self):
        catalogo = {"P": [{"nome": "A"}, {"nome": "B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            arquivo = raiz / "relatorio.json"
            arquivo.write_text("anterior", encoding="utf-8")
            with patch.object(mesclar, "RAIZ", raiz), \
                 patch.object(mesclar, "carregar_catalogo_atual", return_value=catalogo), \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py", "--planejar-consolidacao", "a", "b", str(arquivo)]):
                with self.assertRaises(FileExistsError):
                    mesclar.main()
            self.assertEqual("anterior", arquivo.read_text(encoding="utf-8"))

    def test_limite_inclui_conflitos_indiretos_sem_incluir_outros(self):
        candidatos = [
            {"nome": "A", "sinonimos": ["AB"]},
            {"nome": "B", "sinonimos": ["AB", "BC"]},
            {"nome": "C", "sinonimos": ["BC"]},
            {"nome": "D"},
        ]
        self.assertEqual(["A", "B", "C"], [x["nome"] for x in mesclar.incluir_conflitos_lote(candidatos, 1)])

    def test_traducao_existente_sinaliza_candidato_sem_fundir_dados(self):
        catalogo = [{"nome": "Ganirrelix", "fontes": []}]
        indice = mesclar.indexar_catalogo(catalogo, {"Ganirrelix": "ganirelix"})
        candidato = {"nome": "Ganirelix", "fontes": ["outra fonte"]}

        conflitos = mesclar.conflitos_candidato(candidato, indice)

        self.assertEqual(["Ganirrelix"], [x["registro"]["nome"] for x in conflitos])
        self.assertEqual(["outra fonte"], candidato["fontes"])

    def test_marca_ou_identificador_ambiguo_nao_prova_equivalencia(self):
        catalogo = [
            {"nome": "Ativo A", "marcas": ["Marca X"], "fontes": ["ChEMBL CHEMBL123"]},
            {"nome": "Ativo B", "marcas": ["Marca X"], "fontes": []},
        ]
        indice = mesclar.indexar_catalogo(catalogo, {})
        candidato = {"nome": "Marca X", "fontes": []}
        conflitos = mesclar.conflitos_candidato(candidato, indice)
        relatorio = mesclar.auditar_catalogo({"P": catalogo, "T": {}})

        self.assertEqual({"Ativo A", "Ativo B"}, {x["registro"]["nome"] for x in conflitos})
        self.assertEqual(1, len(relatorio["grupos_de_possivel_conflito"]))
        self.assertIn("não confirma equivalência", relatorio["limitacao"])

    def test_formas_distintas_nao_sao_mescladas_por_remocao_de_sufixo(self):
        catalogo = [{"nome": "Testosterona", "fontes": []}]
        indice = mesclar.indexar_catalogo(catalogo, {"Testosterona": "testosterone"})

        self.assertFalse(mesclar.conflitos_candidato(
            {"nome": "Testosterone Cypionate", "fontes": []}, indice
        ))

    def test_nome_da_forma_e_sinonimos_do_candidato_geram_pendencia(self):
        catalogo = [{
            "nome": "Cipionato de Testosterona",
            "_forma": {"original": "Testosterone Cypionate", "chembl": "CHEMBL1201101"},
            "fontes": [],
        }]
        indice = mesclar.indexar_catalogo(catalogo, {})
        candidato = {"nome": "Outro nome", "sinonimos": ["Testosterone Cypionate"], "fontes": []}

        conflitos = mesclar.conflitos_candidato(candidato, indice)

        self.assertEqual("Cipionato de Testosterona", conflitos[0]["registro"]["nome"])
        self.assertEqual("sinonimo_na_fonte", conflitos[0]["origem_candidato"])

    def test_mesclagem_preserva_candidato_ambiguo_e_relata_conflito(self):
        candidato = {
            "nome": "Ganirelix", "categoria": "Hormônio", "fase": "Aprovado",
            "familia": "hormonal", "fontes": ["fonte preservada"],
        }
        catalogo = {"P": [{"nome": "Ganirrelix", "fontes": []}], "T": {"Ganirrelix": "ganirelix"}}
        arquivos = {
            "data.js": 'P("Ganirrelix", "Hormônio", "Aprovado");',
            "data-mecanismos.js": '{id: "hormonal", peptideos: []}',
            "data-alvos.js": "",
        }
        with tempfile.TemporaryDirectory() as pasta:
            novos = pathlib.Path(pasta)
            arquivo = novos / "novos_teste.py"
            arquivo.write_text("# candidato\n", encoding="utf-8")
            marcador = novos / "_mesclados.json"
            relatorio = novos / "conflitos-identidade.json"
            with patch.object(mesclar, "NOVOS", novos), patch.object(mesclar, "MARC", marcador), \
                 patch.object(mesclar, "CONFLITOS", relatorio), \
                 patch.object(mesclar.runpy, "run_path", return_value={"NOVOS": [candidato]}), \
                 patch.object(mesclar, "ler", side_effect=lambda nome: arquivos[nome]), \
                 patch.object(mesclar, "carregar_catalogo_atual", return_value=catalogo), \
                 patch.object(mesclar, "gravar") as gravar, \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                mesclar.main()

            self.assertTrue(arquivo.exists())
            self.assertFalse(marcador.exists())
            gravar.assert_not_called()
            pendentes = json.loads(relatorio.read_text(encoding="utf-8"))["candidatos"]
            self.assertEqual("Ganirelix", pendentes[0]["nome"])
            self.assertEqual("Ganirrelix", pendentes[0]["conflitos"][0]["registro"]["nome"])

    def test_candidatos_do_mesmo_lote_com_mesmo_slug_ficam_pendentes(self):
        arquivos = {
            "data.js": 'P("Existente", "Hormônio", "Aprovado");',
            "data-mecanismos.js": '{id: "hormonal", peptideos: []}',
            "data-alvos.js": "",
        }
        with tempfile.TemporaryDirectory() as pasta:
            novos = pathlib.Path(pasta)
            for nome in ("novos_a.py", "novos_b.py"):
                (novos / nome).write_text("# candidato\n", encoding="utf-8")
            marcador = novos / "_mesclados.json"
            relatorio = novos / "conflitos-identidade.json"
            candidatos = {
                "novos_a.py": {"nome": "Teste A"},
                "novos_b.py": {"nome": "Teste-A"},
            }
            with patch.object(mesclar, "NOVOS", novos), patch.object(mesclar, "MARC", marcador), \
                 patch.object(mesclar, "CONFLITOS", relatorio), \
                 patch.object(mesclar.runpy, "run_path",
                              side_effect=lambda nome: {"NOVOS": [candidatos[pathlib.Path(nome).name]]}), \
                 patch.object(mesclar, "ler", side_effect=lambda nome: arquivos[nome]), \
                 patch.object(mesclar, "carregar_catalogo_atual", return_value={"P": [], "T": {}}), \
                 patch.object(mesclar, "gravar") as gravar, \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                mesclar.main()

            gravar.assert_not_called()
            self.assertFalse(marcador.exists())
            pendentes = json.loads(relatorio.read_text(encoding="utf-8"))["candidatos"]
            self.assertEqual({"Teste A", "Teste-A"}, {p["nome"] for p in pendentes})
            self.assertEqual({"novos_a.py", "novos_b.py"},
                             {c["registro"]["arquivo"] for c in pendentes[0]["conflitos"]})

    def test_sinonimo_compartilhado_no_lote_nao_escolhe_primeiro_candidato(self):
        arquivos = {
            "data.js": 'P("Existente", "Hormônio", "Aprovado");',
            "data-mecanismos.js": '{id: "hormonal", peptideos: []}',
            "data-alvos.js": "",
        }
        with tempfile.TemporaryDirectory() as pasta:
            novos = pathlib.Path(pasta)
            (novos / "novos_teste.py").write_text("# candidatos\n", encoding="utf-8")
            marcador = novos / "_mesclados.json"
            relatorio = novos / "conflitos-identidade.json"
            candidatos = [
                {"nome": "Ativo A", "categoria": "Hormônio", "fase": "Aprovado",
                 "familia": "hormonal", "sinonimos": ["Alias comum"]},
                {"nome": "Ativo B", "categoria": "Hormônio", "fase": "Aprovado",
                 "familia": "hormonal", "sinonimos": ["Alias comum"]},
            ]
            with patch.object(mesclar, "NOVOS", novos), patch.object(mesclar, "MARC", marcador), \
                 patch.object(mesclar, "CONFLITOS", relatorio), \
                 patch.object(mesclar.runpy, "run_path", return_value={"NOVOS": candidatos}), \
                 patch.object(mesclar, "ler", side_effect=lambda nome: arquivos[nome]), \
                 patch.object(mesclar, "carregar_catalogo_atual", return_value={"P": [], "T": {}}), \
                 patch.object(mesclar, "gravar") as gravar, \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                mesclar.main()
            gravar.assert_not_called()
            self.assertFalse(marcador.exists())
            pendentes = json.loads(relatorio.read_text(encoding="utf-8"))["candidatos"]
            self.assertEqual({"Ativo A", "Ativo B"}, {x["nome"] for x in pendentes})
            self.assertEqual({"Ativo A", "Ativo B"},
                             {c["registro"]["nome"] for x in pendentes for c in x["conflitos"]})


if __name__ == "__main__":
    unittest.main()
