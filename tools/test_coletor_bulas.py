import pathlib
import json
import tempfile
import unittest
import urllib.error
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from unittest.mock import MagicMock, call, patch

from tools import coletar_bulas as coletor


class ColetorBulas(unittest.TestCase):
    def test_forma_exige_ingrediente_ativo_exato_em_todos_os_produtos(self):
        def xml(ingredientes):
            produtos = "".join(
                '<manufacturedProduct><manufacturedProduct>' + "".join(
                    f'<ingredient classCode="ACTIB"><ingredientSubstance><name>{nome}</name></ingredientSubstance></ingredient>'
                    for nome in nomes
                ) + '</manufacturedProduct></manufacturedProduct>'
                for nomes in ingredientes
            )
            return (f'<document xmlns="urn:hl7-org:v3">{produtos}'
                    '<routeCode displayName="INTRAMUSCULAR"/>'
                    '<section><code code="34067-9"/><title>Indications</title>'
                    '<text>Indications apply to this particular presentation only.</text></section></document>').encode()

        forma = {"id": "CHEMBL1", "ingles": "Testosterone Cypionate"}
        candidato = [{"setid": "teste", "title": "Bula", "published_date": "2026-01-01"}]
        for ingredientes, esperado in (
            ([["TESTOSTERONE CYPIONATE"]], True),
            ([["TESTOSTERONE"]], False),
            ([["TESTOSTERONE ENANTHATE"]], False),
            ([["TESTOSTERONE CYPIONATE", "OTHER"]], False),
            ([["TESTOSTERONE CYPIONATE"], ["TESTOSTERONE ENANTHATE"]], False),
            ([[]], False),
        ):
            with self.subTest(ingredientes=ingredientes), \
                    patch.object(coletor, "candidatos", return_value=candidato), \
                    patch.object(coletor, "baixar", return_value=xml(ingredientes)):
                dados = coletor.coletar_forma(forma)
            self.assertEqual(esperado, dados is not None)
            if dados:
                self.assertEqual("CHEMBL1", dados["formaId"])
                self.assertIn("indicacoes", dados["bulas"][0]["secoes"])
                self.assertNotIn("pt", dados["bulas"][0]["secoes"]["indicacoes"])

    def test_coleta_de_formas_preserva_bula_anterior_quando_nao_confirmada(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            dados = raiz / "dados"
            dados.mkdir()
            bulas = dados / "bulas"
            bulas.mkdir()
            formas = bulas / "formas"
            formas.mkdir()
            itens = {"itens": [{"c": "CHEMBL1", "g": "ativo", "n": "Example Ester", "e": "Example Ester"}]}
            (dados / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(itens) + ";", encoding="utf-8")
            (formas / "index.json").write_text('["CHEMBL1"]', encoding="utf-8")
            arquivo = formas / "CHEMBL1.json"
            anterior = {"formaId": "CHEMBL1", "bulas": [{"titulo": "Anterior"}], "coletadaEm": "2025-01-01"}
            arquivo.write_text(json.dumps(anterior), encoding="utf-8")
            with patch.object(coletor, "raiz", raiz), patch.object(coletor, "PASTA", bulas), \
                    patch.object(coletor, "coletar_forma", return_value=None):
                coletor.coletar_formas(1)
            atual = json.loads(arquivo.read_text(encoding="utf-8"))
            self.assertEqual(anterior["bulas"], atual["bulas"])
            self.assertEqual("2025-01-01", atual["coletadaEm"])
            self.assertEqual("nao_identificada", atual["ultimaTentativa"]["status"])
            self.assertEqual("nao_identificada", json.loads((bulas / "formas-progresso.json").read_text())["CHEMBL1"]["status"])

    def test_forma_nao_sobrescreve_bula_legada_do_mesmo_nome(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            dados = raiz / "dados"
            dados.mkdir()
            bulas = dados / "bulas"
            bulas.mkdir()
            itens = {"itens": [{"c": "CHEMBL1", "g": "ativo", "n": "Example", "e": "Example Besylate"}]}
            (dados / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(itens) + ";", encoding="utf-8")
            legado = bulas / "example.json"
            legado.write_text('{"bulas":[{"titulo":"original"}]}', encoding="utf-8")
            (bulas / "index.json").write_text('["example"]', encoding="utf-8")
            resultado = {"formaId": "CHEMBL1", "bulas": [{"titulo": "Específica"}]}
            with patch.object(coletor, "raiz", raiz), patch.object(coletor, "PASTA", bulas), \
                    patch.object(coletor, "coletar_forma", return_value=resultado):
                coletor.coletar_formas(1)
            self.assertEqual("original", json.loads(legado.read_text(encoding="utf-8"))["bulas"][0]["titulo"])
            self.assertEqual("CHEMBL1", json.loads((bulas / "formas" / "CHEMBL1.json").read_text(encoding="utf-8"))["formaId"])
            self.assertEqual(["CHEMBL1"], json.loads((bulas / "formas" / "index.json").read_text(encoding="utf-8")))
            self.assertEqual(["example"], json.loads((bulas / "index.json").read_text(encoding="utf-8")))

    def test_forma_falha_sem_avancar_progresso(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            dados = raiz / "dados"
            dados.mkdir()
            itens = {"itens": [{"c": "CHEMBL1", "g": "ativo", "n": "Example", "e": "Example Ester"}]}
            (dados / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(itens) + ";", encoding="utf-8")
            with patch.object(coletor, "raiz", raiz), patch.object(coletor, "PASTA", dados / "bulas"), \
                    patch.object(coletor, "coletar_forma", side_effect=urllib.error.URLError("indisponível")):
                with self.assertRaises(urllib.error.URLError):
                    coletor.coletar_formas(1)
            self.assertFalse((dados / "bulas" / "formas-progresso.json").exists())

    def test_colisao_de_slug_entre_formas_e_rejeitada(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            dados = raiz / "dados"
            dados.mkdir()
            itens = {"itens": [
                {"c": "CHEMBL1", "g": "ativo", "n": "Example Ester", "e": "Example Ester"},
                {"c": "CHEMBL2", "g": "outro", "n": "Example-Ester", "e": "Other Ester"},
            ]}
            (dados / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(itens) + ";", encoding="utf-8")
            with patch.object(coletor, "raiz", raiz), patch.object(coletor, "PASTA", dados / "bulas"), \
                    patch.object(coletor, "coletar_forma") as coleta:
                with self.assertRaisesRegex(ValueError, "duplicado"):
                    coletor.coletar_formas(1)
                coleta.assert_not_called()

    def test_coleta_registra_quando_a_bula_foi_baixada(self):
        xml = b'''<document xmlns="urn:hl7-org:v3">
          <component><structuredBody>
            <component><section><code code="34070-3"/><title>Contraindications</title><text>Contraindications include a sufficiently long sample text.</text></section></component>
            <routeCode displayName="ORAL"/>
          </structuredBody></component>
        </document>'''
        with patch.object(coletor, "candidatos", return_value=[
            {"setid": "setid-teste", "title": "Bula teste", "published_date": "2026-01-01"}
        ]), patch.object(coletor, "baixar", return_value=xml), \
             patch.object(coletor, "para_pt_longo", side_effect=lambda texto: texto):
            dados = coletor.coletar_item("Exemplo", "example")
        self.assertEqual("DailyMed (NIH/NLM)", dados["fonte"])
        self.assertIsNotNone(datetime.fromisoformat(dados["coletadaEm"]))
        self.assertEqual(1, len(dados["bulas"]))

    def test_limite_429_respeita_retry_after_e_bloqueia_outras_requisicoes(self):
        cabecalhos = Message()
        cabecalhos["Retry-After"] = "75"
        erro = urllib.error.HTTPError("https://example.invalid", 429, "limite", cabecalhos, None)
        resposta = MagicMock()
        resposta.__enter__.return_value.read.return_value = b"ok"

        def abrir(*args, **kwargs):
            self.assertTrue(coletor.TRAVA_DAILYMED.locked())
            if abrir.chamadas == 0:
                abrir.chamadas += 1
                raise erro
            return resposta

        abrir.chamadas = 0
        with patch.object(coletor.urllib.request, "urlopen", side_effect=abrir), \
             patch.object(coletor.time, "sleep") as dormir:
            with ThreadPoolExecutor(max_workers=2) as executor:
                resultados = list(executor.map(coletor.baixar, ["https://example.invalid"] * 2))
        self.assertEqual([b"ok", b"ok"], resultados)
        self.assertEqual([call(1), call(75), call(1), call(1)], dormir.call_args_list)

    def test_retry_after_com_data_e_valor_invalido(self):
        cabecalhos = Message()
        cabecalhos["Retry-After"] = "Wed, 21 Oct 2015 07:28:00 GMT"
        erro = urllib.error.HTTPError("https://example.invalid", 429, "limite", cabecalhos, None)
        with patch.object(coletor.time, "time", return_value=1445412400):
            self.assertEqual(80, coletor.espera_limite(erro, 0))
        cabecalhos.replace_header("Retry-After", "inválido")
        self.assertEqual(60, coletor.espera_limite(erro, 1))

    def test_limite_persistente_interrompe_novas_consultas(self):
        erro = urllib.error.HTTPError("https://example.invalid", 429, "limite", Message(), None)
        coletor.LIMITE_EXCEDIDO.clear()
        self.addCleanup(coletor.LIMITE_EXCEDIDO.clear)
        with patch.object(coletor.urllib.request, "urlopen", side_effect=erro) as abrir, \
             patch.object(coletor.time, "sleep") as dormir:
            with self.assertRaises(urllib.error.HTTPError):
                coletor.baixar("https://example.invalid")
            with self.assertRaisesRegex(RuntimeError, "limite persistente"):
                coletor.baixar("https://example.invalid")
        self.assertEqual(3, abrir.call_count)
        self.assertEqual([call(1), call(30), call(1), call(60), call(1)], dormir.call_args_list)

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
