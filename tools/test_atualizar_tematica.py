import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import atualizar_tematica as tema


def estudo(intervencoes, fases=None, tipo="INTERVENTIONAL"):
    return {"protocolSection": {
        "identificationModule": {"nctId": "NCT01234567"},
        "conditionsModule": {"conditions": ["Cancer", "Obesity"]},
        "designModule": {"studyType": tipo, "phases": fases or []},
        "armsInterventionsModule": {"interventions": intervencoes},
    }}


class BuscaTematica(unittest.TestCase):
    def test_intervencao_unica_e_fase_do_estudo_sem_presumir_tipo(self):
        candidato = tema.candidato(estudo([
            {"type": "DRUG", "name": "ABC-123", "otherNames": ["outra designação"]},
            {"type": "DRUG", "name": "Placebo"},
        ], ["PHASE2"]), "metabolismo e obesidade")
        ficha = tema.ficha(candidato)
        self.assertEqual("ABC-123", ficha["nome"])
        self.assertEqual("Em investigação", ficha["fase"])
        self.assertEqual("desconhecido", ficha["tipo"])
        self.assertIsNone(ficha["familia"])
        self.assertIn("fase 2 para o estudo", ficha["evidencia"])
        self.assertIn("NCT01234567", ficha["fontes"][0])
        self.assertNotIn("outra designação", ficha.get("sinonimos", []))

    def test_combinação_multiplos_farmacos_e_nomes_nao_codificados_sao_ignorados(self):
        casos = [
            [{"type": "DRUG", "name": "ABC-123", "description": "combination with another drug"}],
            [{"type": "DRUG", "name": "ABC-123"}, {"type": "BIOLOGICAL", "name": "DEF-456"}],
            [{"type": "DRUG", "name": "Insulin"}],
            [{"type": "DRUG", "name": "ABC-123 + DEF-456"}],
            [{"type": "DRUG", "name": "ABC-123", "description": "Adeno-associated viral vector"}],
        ]
        for intervenções in casos:
            with self.subTest(intervenções=intervenções):
                self.assertIsNone(tema.candidato(estudo(intervenções), "câncer"))
        self.assertIsNone(tema.candidato(estudo([{"type": "DRUG", "name": "ABC-123"}],
                                                tipo="OBSERVATIONAL"), "câncer"))
        self.assertIsNone(tema.candidato(estudo([{"type": "DRUG", "name": "ABC-123"}]),
                                         "pele e reparo"))
        vacina = estudo([{"type": "BIOLOGICAL", "name": "CRV-101"}])
        vacina["protocolSection"]["descriptionModule"] = {"briefSummary": "Investigational vaccine"}
        self.assertIsNone(tema.candidato(vacina, "câncer"))

    def test_outras_designacoes_servem_para_evitar_duplicidade(self):
        fila = [
            {"nome": "ABC-123", "nomes": ["ABC-123", "existente"], "nct": "NCT01234567"},
            {"nome": "DEF-456", "nomes": ["DEF-456", "XYZ-999"], "nct": "NCT01234568"},
            {"nome": "XYZ 999", "nomes": ["XYZ 999"], "nct": "NCT01234569"},
        ]
        resultado = tema.selecionar(fila, {tema.coletar_sinonimos.chave("Existente")})
        self.assertEqual(["DEF-456"], [x["nome"] for x in resultado])

    def test_deduplicacao_considera_identificadores_dos_itens_existentes(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "dados").mkdir()
            (raiz / "dados" / "data-extra.js").write_text("", encoding="utf-8")
            (raiz / "dados" / "sinonimos-chembl.json").write_text(json.dumps({
                "itens": {"primeiro": {"situacao": "encontrado", "chembl": "CHEMBL123"},
                          "removido": {"situacao": "encontrado", "chembl": "CHEMBL999"}}
            }), encoding="utf-8")
            dados = {"P": [{"nome": "Primeiro", "fontes": ["ChEMBL CHEMBL456"]}]}
            with patch.object(tema, "RAIZ", raiz), patch.object(tema.atualizar, "catalogo", return_value=[]):
                chaves = tema.chaves_catalogo(dados)
        self.assertIn("chembl123", chaves)
        self.assertIn("chembl456", chaves)
        self.assertNotIn("chembl999", chaves)

    def test_sinonimo_do_chembl_impede_duplicata_e_ambiguo_nao_e_publicado(self):
        fila = [{"nome": "AZD6244", "nomes": ["AZD6244"]}, {"nome": "ABC-123", "nomes": ["ABC-123"]}]
        consultas = [
            {"situacao": "encontrado", "sinonimos": ["AZD-6244", "Selumetinib"]},
            {"situacao": "ambiguo"},
        ]
        with patch.object(tema.coletar_sinonimos, "consulta", side_effect=consultas):
            enriquecidos = tema.conferir_sinonimos(fila)
        self.assertEqual([], tema.selecionar(enriquecidos, {tema.coletar_sinonimos.chave("Selumetinib")}))

    def test_falha_de_rede_nao_grava_estado_parcial(self):
        with tempfile.TemporaryDirectory() as pasta:
            estado = Path(pasta) / "estado.json"
            original = json.dumps({"paginas": {}, "fila": []})
            estado.write_text(original, encoding="utf-8")
            with patch.object(tema, "ESTADO", estado), \
                 patch.object(tema.gerar_fichas, "despejar", return_value={"P": []}), \
                 patch.object(tema, "chaves_catalogo", return_value=set()), \
                 patch.object(tema.coletar_alvos, "pedir", side_effect=[{"studies": []}, RuntimeError("rede")]), \
                 patch("sys.argv", ["atualizar_tematica.py"]):
                with self.assertRaises(RuntimeError):
                    tema.main()
            self.assertEqual(original, estado.read_text(encoding="utf-8"))

    def test_validacao_falha_desfaz_importacao_sem_perder_dados_anteriores(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            novos = raiz / "novos"
            novos.mkdir()
            arquivo = raiz / "data.js"
            arquivo.write_bytes(b"anterior")
            marcador = novos / "_mesclados.json"
            marcador.write_bytes(b"[]")

            def mesclar(*args, **kwargs):
                arquivo.write_bytes(b"alterado")
                marcador.write_bytes(b'["novo"]')
                return type("Resultado", (), {"stdout": "mesclados: 1", "stderr": "", "returncode": 0})()

            with patch.object(tema, "RAIZ", raiz), patch.object(tema, "NOVOS", novos), \
                 patch.object(tema.atualizar_chembl, "ARQ", ["data.js"]), \
                 patch.object(tema.atualizar_chembl, "contar", return_value=100), \
                 patch.object(tema.subprocess, "run", side_effect=mesclar):
                with self.assertRaises(RuntimeError):
                    tema.importar([{"nome": "ABC-123"}], 100)
            self.assertEqual(b"anterior", arquivo.read_bytes())
            self.assertEqual(b"[]", marcador.read_bytes())
            self.assertEqual(["_mesclados.json"], [f.name for f in novos.iterdir()])


if __name__ == "__main__":
    unittest.main()
