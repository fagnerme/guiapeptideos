import contextlib
import difflib
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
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
                             referencias[arquivo.relative_to(raiz).as_posix()]["sha256"])
            self.assertTrue(referencias[imagem.relative_to(raiz).as_posix()]["nome_corresponde"])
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

    def test_backup_verificado_preserva_arquivos_e_diagnostico(self):
        catalogo = {"P": [{"nome": "Ativo A"}, {"nome": "Ativo B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            arquivo = raiz / "dados" / "data.js"
            conteudo = b'Ativo A e ativo-b\r\n'
            arquivo.write_bytes(conteudo)
            plano = mesclar.planejar_consolidacao(catalogo, "ativo-a", "ativo-b", raiz)
            backup = raiz / "copia.zip"
            self.assertEqual(1, mesclar.backup_consolidacao(plano, raiz, backup))
            with zipfile.ZipFile(backup) as copia:
                self.assertEqual(conteudo, copia.read("arquivos/dados/data.js"))
                self.assertEqual(plano, json.loads(copia.read("diagnostico.json")))
            with self.assertRaises(FileExistsError):
                mesclar.backup_consolidacao(plano, raiz, backup)
            self.assertEqual(conteudo, arquivo.read_bytes())

    def test_backup_rejeita_alteracoes_e_caminhos_inseguros(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            arquivo = raiz / "dados" / "data.js"
            arquivo.write_bytes(b"novo")
            backup = raiz / "copia.zip"
            casos = [
                {"arquivo": "dados/data.js", "sha256": hashlib.sha256(b"antigo").hexdigest()},
                {"arquivo": "../segredo", "sha256": "0" * 64},
                {"arquivo": ".git/config", "sha256": "0" * 64},
            ]
            for ref in casos:
                with self.subTest(ref=ref), self.assertRaises(ValueError):
                    mesclar.backup_consolidacao({"arquivos_com_indicios": [ref]}, raiz, backup)
                self.assertFalse(backup.exists())

    def test_recuperacao_em_pasta_nova_nao_altera_projeto(self):
        catalogo = {"P": [{"nome": "Ativo A"}, {"nome": "Ativo B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            arquivo = raiz / "dados" / "data.js"
            arquivo.write_bytes(b"Ativo A original")
            plano = mesclar.planejar_consolidacao(catalogo, "ativo-a", "ativo-b", raiz)
            backup = raiz / "copia.zip"
            mesclar.backup_consolidacao(plano, raiz, backup)
            arquivo.write_bytes(b"alteracao posterior")
            destino = raiz / "recuperacao"

            saida = io.StringIO()
            with patch.object(mesclar, "RAIZ", raiz), \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py", "--recuperar-backup", str(backup), str(destino)]), \
                 contextlib.redirect_stdout(saida):
                mesclar.main()
            self.assertIn("Recuperados 1 arquivos", saida.getvalue())
            self.assertEqual(b"Ativo A original", (destino / "arquivos" / "dados" / "data.js").read_bytes())
            self.assertEqual(plano, json.loads((destino / "diagnostico.json").read_text(encoding="utf-8")))
            self.assertEqual(b"alteracao posterior", arquivo.read_bytes())
            with self.assertRaises(FileExistsError):
                mesclar.recuperar_backup_em_pasta(backup, raiz, destino)
            self.assertEqual(b"alteracao posterior", arquivo.read_bytes())

    def test_recuperacao_rejeita_backup_adulterado_e_caminho_inseguro(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            backup = raiz / "copia.zip"
            destino = raiz / "recuperacao"
            for nome, hash_esperado in (("dados/data.js", "0" * 64),
                                        ("../fora", hashlib.sha256(b"conteudo").hexdigest()),
                                        ("dados/./data.js", hashlib.sha256(b"conteudo").hexdigest())):
                plano = {"arquivos_com_indicios": [{"arquivo": nome, "sha256": hash_esperado}]}
                with zipfile.ZipFile(backup, "w") as copia:
                    copia.writestr("diagnostico.json", json.dumps(plano))
                    copia.writestr("arquivos/" + nome, b"conteudo")
                with self.subTest(nome=nome), self.assertRaises(ValueError):
                    mesclar.recuperar_backup_em_pasta(backup, raiz, destino)
                self.assertFalse(destino.exists())

    def test_recuperacao_incompleta_preserva_projeto_e_pasta_para_inspecao(self):
        catalogo = {"P": [{"nome": "Ativo A"}, {"nome": "Ativo B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            arquivo = raiz / "dados.js"
            arquivo.write_bytes(b"Ativo A")
            plano = mesclar.planejar_consolidacao(catalogo, "ativo-a", "ativo-b", raiz)
            backup = raiz / "copia.zip"
            mesclar.backup_consolidacao(plano, raiz, backup)
            destino = raiz / "recuperacao"
            abrir = pathlib.Path.open

            def abrir_com_falha(caminho, *args, **kwargs):
                if caminho == destino / "arquivos" / "dados.js":
                    raise OSError("falha simulada")
                return abrir(caminho, *args, **kwargs)

            with patch.object(pathlib.Path, "open", abrir_com_falha):
                with self.assertRaisesRegex(OSError, "Recuperação incompleta"):
                    mesclar.recuperar_backup_em_pasta(backup, raiz, destino)
            self.assertTrue((destino / "diagnostico.json").exists())
            self.assertEqual(b"Ativo A", arquivo.read_bytes())

    def test_comparacao_do_backup_identifica_arquivos_alterados_e_ausentes(self):
        catalogo = {"P": [{"nome": "Ativo A"}, {"nome": "Ativo B"}]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            for nome in ("a.js", "b.js", "c.js"):
                (raiz / nome).write_bytes(b"Ativo A")
            plano = mesclar.planejar_consolidacao(catalogo, "ativo-a", "ativo-b", raiz)
            backup = raiz / "copia.zip"
            mesclar.backup_consolidacao(plano, raiz, backup)
            (raiz / "b.js").write_bytes(b"modificado")
            (raiz / "c.js").unlink()
            relatorio = raiz / "comparacao.json"
            with patch.object(mesclar, "RAIZ", raiz), \
                 patch.object(mesclar.sys, "argv", ["mesclar_novos.py", "--comparar-backup", str(backup), str(relatorio)]), \
                 contextlib.redirect_stdout(io.StringIO()):
                mesclar.main()
                with self.assertRaises(FileExistsError):
                    mesclar.main()
            dados = json.loads(relatorio.read_text(encoding="utf-8"))
            estados = {item["arquivo"]: item for item in dados["arquivos"]}
            self.assertEqual("inalterado", estados["a.js"]["estado"])
            self.assertEqual("alterado", estados["b.js"]["estado"])
            self.assertEqual(hashlib.sha256(b"modificado").hexdigest(), estados["b.js"]["sha256_atual"])
            self.assertEqual("ausente", estados["c.js"]["estado"])
            self.assertIsNone(estados["c.js"]["sha256_atual"])
            self.assertEqual(b"modificado", (raiz / "b.js").read_bytes())
            self.assertFalse((raiz / "c.js").exists())

    def test_patch_reversivel_recusa_qualquer_edicao_posterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            caminho = raiz / "dados.js"
            original = [f"linha {i}\n" for i in range(20)]
            alterado = original.copy()
            alterado[3] = "linha consolidada\n"
            caminho.write_text("".join(original), encoding="utf-8", newline="")
            patch = raiz / "proposta.patch"
            patch.write_text("".join(difflib.unified_diff(original, alterado, "a/dados.js", "b/dados.js")),
                             encoding="utf-8", newline="")
            registro = raiz / "registro.json"

            mesclar.aplicar_patch_consolidacao(raiz, patch, registro)
            self.assertEqual("consolidacao-patch-v1", json.loads(registro.read_text(encoding="utf-8"))["formato"])
            alterado[18] = "edicao posterior\n"
            caminho.write_text("".join(alterado), encoding="utf-8", newline="")
            with self.assertRaisesRegex(ValueError, "alterados após"):
                mesclar.reverter_patch_consolidacao(raiz, registro)
            self.assertEqual("".join(alterado), caminho.read_text(encoding="utf-8"))
            alterado[18] = original[18]
            caminho.write_text("".join(alterado), encoding="utf-8", newline="")
            mesclar.reverter_patch_consolidacao(raiz, registro)
            self.assertEqual("".join(original), caminho.read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                mesclar.reverter_patch_consolidacao(raiz, registro)

    def test_patch_recusa_conflitos_sem_alterar_outros_arquivos(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            a, b = raiz / "a.js", raiz / "b.js"
            a.write_text("original a\n", encoding="utf-8")
            b.write_text("original b\n", encoding="utf-8")
            patch = raiz / "proposta.patch"
            patch.write_text(
                "--- a/a.js\n+++ b/a.js\n@@ -1 +1 @@\n-original a\n+novo a\n"
                "--- a/b.js\n+++ b/b.js\n@@ -1 +1 @@\n-original b\n+novo b\n", encoding="utf-8")
            registro = raiz / "registro.json"
            mesclar.aplicar_patch_consolidacao(raiz, patch, registro)
            b.write_text("alteracao posterior\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "alterados após"):
                mesclar.reverter_patch_consolidacao(raiz, registro)
            self.assertEqual("novo a\n", a.read_text(encoding="utf-8"))
            self.assertEqual("alteracao posterior\n", b.read_text(encoding="utf-8"))

    def test_patch_recusa_caminhos_inseguros_e_registro_existente(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            caminho = raiz / "dados.js"
            caminho.write_text("original\n", encoding="utf-8")
            patch = raiz / "proposta.patch"
            registro = raiz / "registro.patch"
            registro.write_text("registro existente", encoding="utf-8")
            patch.write_text("--- a/dados.js\n+++ b/dados.js\n@@ -1 +1 @@\n-original\n+novo\n", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                mesclar.aplicar_patch_consolidacao(raiz, patch, registro)
            self.assertEqual("original\n", caminho.read_text(encoding="utf-8"))
            patch.write_text("--- a/.git/config\n+++ b/.git/config\n@@ -1 +1 @@\n-a\n+b\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                mesclar.aplicar_patch_consolidacao(raiz, patch, raiz / "outro.patch")
            self.assertFalse((raiz / "outro.patch").exists())

    def test_patch_reverte_criacao_e_exclusao_de_arquivos(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            original = raiz / "original.js"
            original.write_bytes(b"conteudo antigo\n")
            patch = raiz / "proposta.patch"
            patch.write_bytes(
                b"diff --git a/original.js b/original.js\n"
                b"deleted file mode 100644\n--- a/original.js\n+++ /dev/null\n"
                b"@@ -1 +0,0 @@\n-conteudo antigo\n"
                b"diff --git a/novo.js b/novo.js\n"
                b"new file mode 100644\n--- /dev/null\n+++ b/novo.js\n"
                b"@@ -0,0 +1 @@\n+conteudo novo\n"
            )
            registro = raiz / "registro.json"
            mesclar.aplicar_patch_consolidacao(raiz, patch, registro)
            self.assertFalse(original.exists())
            self.assertEqual(b"conteudo novo\n", (raiz / "novo.js").read_bytes())
            mesclar.reverter_patch_consolidacao(raiz, registro)
            self.assertEqual(b"conteudo antigo\n", original.read_bytes())
            self.assertFalse((raiz / "novo.js").exists())

    def test_comandos_de_aplicacao_e_reversao_do_patch(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            caminho, alteracao, registro = raiz / "dados.js", raiz / "mudanca.patch", raiz / "registro.json"
            caminho.write_bytes(b"antes\n")
            alteracao.write_bytes(b"--- a/dados.js\n+++ b/dados.js\n@@ -1 +1 @@\n-antes\n+depois\n")
            with patch.object(mesclar, "RAIZ", raiz), contextlib.redirect_stdout(io.StringIO()):
                with patch.object(mesclar.sys, "argv", ["mesclar_novos.py", "--aplicar-consolidacao", str(alteracao), str(registro)]):
                    mesclar.main()
                self.assertEqual(b"depois\n", caminho.read_bytes())
                with patch.object(mesclar.sys, "argv", ["mesclar_novos.py", "--reverter-consolidacao", str(registro)]):
                    mesclar.main()
            self.assertEqual(b"antes\n", caminho.read_bytes())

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

    def test_auditoria_nao_oculta_fichas_com_mesmo_endereco(self):
        catalogo = [{"nome": "Ativo A"}, {"nome": "Ativo-A"}, {"nome": "Outro"}]
        relatorio = mesclar.auditar_catalogo({"P": catalogo, "T": {}})
        self.assertEqual([{"id": "ativo-a", "nomes": ["Ativo A", "Ativo-A"]}],
                         relatorio["enderecos_duplicados"])
        self.assertEqual(3, relatorio["registros_analisados"])

    def test_revisao_preserva_fontes_e_so_reconhece_identidade_ja_confirmada(self):
        catalogo = [
            {"nome": "Ativo A", "marcas": ["Marca X"], "fontes": ["fonte oficial A"],
             "_identidadeConfirmada": "ativo"},
            {"nome": "Ativo B", "marcas": ["Marca X"], "fontes": ["fonte oficial B"],
             "_identidadeConfirmada": "ativo"},
            {"nome": "Ativo C", "marcas": ["Marca Y"], "fontes": ["ChEMBL CHEMBL123"]},
            {"nome": "Ativo D", "marcas": ["Marca Y"], "fontes": ["ChEMBL CHEMBL123"]},
        ]
        relatorio = mesclar.revisar_identidade({"P": catalogo, "T": {}})
        grupos = {g["chave"]: g for g in relatorio["grupos_de_possivel_conflito"]}
        self.assertEqual("identidade_previamente_confirmada", grupos["marca-x"]["estado"])
        self.assertEqual("inconclusivo", grupos["marca-y"]["estado"])
        self.assertEqual("inconclusivo", grupos["chembl123"]["estado"])
        self.assertEqual(["fonte oficial A"], grupos["marca-x"]["registros"][0]["fontes_cadastradas"][0]["fontes"])
        self.assertEqual({"identidade_previamente_confirmada": 1, "inconclusivo": 2},
                         relatorio["resumo_revisao"])

    def test_revisao_nao_confirma_endereco_ambiguo_ou_grupos_diferentes(self):
        catalogo = [
            {"nome": "Ativo A", "marcas": ["Marca X"], "_identidadeConfirmada": "ativo"},
            {"nome": "Ativo-A", "_identidadeConfirmada": "ativo"},
            {"nome": "Ativo B", "marcas": ["Marca X"], "_identidadeConfirmada": "ativo"},
            {"nome": "Ativo C", "marcas": ["Marca Y"], "_identidadeConfirmada": "outro"},
            {"nome": "Ativo D", "marcas": ["Marca Y"], "_identidadeConfirmada": "ativo"},
        ]
        relatorio = mesclar.revisar_identidade({"P": catalogo, "T": {}})
        grupos = {g["chave"]: g for g in relatorio["grupos_de_possivel_conflito"]}
        self.assertEqual("inconclusivo", grupos["marca-x"]["estado"])
        self.assertEqual("inconclusivo", grupos["marca-y"]["estado"])
        self.assertEqual(2, len(grupos["marca-x"]["registros"][0]["fontes_cadastradas"]))

    def test_relatorio_falha_sem_substituir_versao_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = pathlib.Path(pasta) / "relatorio.json"
            destino.write_text("anterior", encoding="utf-8")
            with patch.object(mesclar.json, "dump", side_effect=ValueError("erro simulado")):
                with self.assertRaisesRegex(ValueError, "erro simulado"):
                    mesclar.gravar_relatorio_identidade(destino, {})
            self.assertEqual("anterior", destino.read_text(encoding="utf-8"))
            self.assertEqual([destino], list(pathlib.Path(pasta).iterdir()))
            mesclar.gravar_relatorio_identidade(destino, {"estado": "inconclusivo"})
            self.assertEqual({"estado": "inconclusivo"}, json.loads(destino.read_text(encoding="utf-8")))

    def test_revisao_reune_snapshot_de_bula_sem_confirmar_identidade(self):
        catalogo = {"P": [{"nome": "Ativo A", "marcas": ["Marca"]},
                          {"nome": "Ativo B", "marcas": ["Marca"]}], "T": {}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            bulas = raiz / "dados" / "bulas"
            bulas.mkdir(parents=True)
            (bulas / "ativo-a.json").write_text(json.dumps({
                "fonte": "DailyMed", "coletadaEm": "2026-01-01",
                "bulas": [{"setid": "id", "titulo": "Produto", "secoes": {}}],
            }), encoding="utf-8")
            with patch.object(mesclar, "RAIZ", raiz):
                grupo = mesclar.revisar_identidade(catalogo)["grupos_de_possivel_conflito"][0]
            registros = {r["id"]: r["fontes_cadastradas"][0] for r in grupo["registros"]}
            self.assertEqual("inconclusivo", grupo["estado"])
            self.assertEqual("id", registros["ativo-a"]["snapshot_bulas"]["bulas"][0]["setid"])
            self.assertIsNone(registros["ativo-b"]["snapshot_bulas"])

    def test_validacao_dailymed_exige_ingrediente_unico_e_preserva_inconclusivos(self):
        identificador = "11111111-2222-3333-4444-555555555555"
        def xml(ingredientes):
            ativos = "".join(
                f'<ingredient classCode="ACTIB"><ingredientSubstance><code code="ABCD123456"/>'
                f'<name>{nome}</name><activeMoiety><activeMoiety><name>{base}</name>'
                f'</activeMoiety></activeMoiety></ingredientSubstance></ingredient>'
                for nome, base in ingredientes
            )
            return (f'<document xmlns="urn:hl7-org:v3"><setId root="{identificador}"/>'
                    f'<manufacturedProduct><manufacturedProduct>{ativos}</manufacturedProduct>'
                    f'</manufacturedProduct></document>').encode()
        dados = {"P": [{"nome": "Ativo A", "marcas": ["Marca"]},
                       {"nome": "Ativo B", "marcas": ["Marca"]}], "T": {"Ativo A": "example"}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            bulas = raiz / "dados" / "bulas"
            bulas.mkdir(parents=True)
            (bulas / "ativo-a.json").write_text(json.dumps({
                "bulas": [{"setid": identificador, "titulo": "Produto"}],
            }), encoding="utf-8")
            for ingredientes, esperado in (
                ([("Example Acetate", "Example")], "nome_compativel"),
                ([("Example Acetate", "Example"), ("Outro", "Outro")], "nao_confirmada"),
                ([("Diferente", "Diferente")], "nao_confirmada"),
            ):
                with self.subTest(ingredientes=ingredientes), patch.object(mesclar, "RAIZ", raiz):
                    relatorio = mesclar.revisar_identidade(dados)
                    mesclar.validar_fontes_dailymed(relatorio, dados, {}, lambda _: xml(ingredientes))
                grupo = relatorio["grupos_de_possivel_conflito"][0]
                bula = grupo["registros"][0]["fontes_cadastradas"][0]["snapshot_bulas"]["bulas"][0]
                self.assertEqual(esperado, bula["validacao"]["estado"])
                self.assertEqual("inconclusivo", grupo["estado"])
                self.assertEqual("consultada", relatorio["fontes_dailymed"][identificador]["estado"])

    def test_validacao_dailymed_registra_falha_e_nao_confirma_outro_documento(self):
        import urllib.error
        identificador = "11111111-2222-3333-4444-555555555555"
        xml = b'<document xmlns="urn:hl7-org:v3"><setId root="outro"/></document>'
        with self.assertRaisesRegex(ValueError, "não corresponde"):
            mesclar.produtos_dailymed(xml, identificador)
        dados = {"P": [{"nome": "A", "marcas": ["Marca"]},
                       {"nome": "B", "marcas": ["Marca"]}], "T": {}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            bulas = raiz / "dados" / "bulas"
            bulas.mkdir(parents=True)
            (bulas / "a.json").write_text(json.dumps({"bulas": [{"setid": identificador}]}), encoding="utf-8")
            with patch.object(mesclar, "RAIZ", raiz):
                relatorio = mesclar.revisar_identidade(dados)
                def indisponivel(_):
                    raise urllib.error.URLError("indisponível")
                mesclar.validar_fontes_dailymed(relatorio, dados, {}, indisponivel)
                resultado = relatorio["fontes_dailymed"][identificador]
                self.assertEqual("falha", resultado["estado"])
                self.assertIn("indisponível", resultado["erro"])
                anterior = {"fontes_dailymed": relatorio["fontes_dailymed"]}
                relatorio = mesclar.revisar_identidade(dados)
                mesclar.validar_fontes_dailymed(relatorio, dados, anterior, lambda _: self.fail("consulta repetida"))
                self.assertEqual("falha", relatorio["fontes_dailymed"][identificador]["estado"])

    def test_validacao_prioriza_documentos_nunca_consultados_sobre_os_antigos(self):
        antigo = "11111111-2222-3333-4444-555555555555"
        novo = "22222222-2222-3333-4444-555555555555"
        dados = {"P": [{"nome": "A", "marcas": ["Marca"]},
                       {"nome": "B", "marcas": ["Marca"]}], "T": {}}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            bulas = raiz / "dados" / "bulas"
            bulas.mkdir(parents=True)
            for nome, setid in (("a", antigo), ("b", novo)):
                (bulas / (nome + ".json")).write_text(json.dumps({"bulas": [{"setid": setid}]}), encoding="utf-8")
            anterior = {"fontes_dailymed": {antigo: {
                "estado": "falha", "consultado_em": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
            }}}
            chamadas = []
            def baixar(url):
                chamadas.append(url)
                raise ValueError("erro simulado")
            with patch.object(mesclar, "RAIZ", raiz):
                relatorio = mesclar.revisar_identidade(dados)
                mesclar.validar_fontes_dailymed(relatorio, dados, anterior, baixar, limite=1)
            self.assertIn(novo, chamadas[0])
            self.assertEqual(1, len(chamadas))
            self.assertEqual(anterior["fontes_dailymed"][antigo], relatorio["fontes_dailymed"][antigo])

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
