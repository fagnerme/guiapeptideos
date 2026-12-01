import pathlib
import tempfile
import unittest
import urllib.error
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from unittest.mock import MagicMock, call, patch

from tools import coletar_bulas as coletor


class ColetorBulas(unittest.TestCase):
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
