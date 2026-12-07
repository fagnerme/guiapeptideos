import unittest
from unittest.mock import patch

from tools import atualizar_laboratorio as laboratorio


class BuscaLaboratorio(unittest.TestCase):
    def test_somente_ensaio_celular_in_vitro_do_tema(self):
        ensaio = {"assay_chembl_id": "CHEMBL123", "bao_label": "cell-based format",
                  "description": "In vitro cancer cell assay"}
        self.assertTrue(laboratorio.ensaio_valido(ensaio, "cancer"))
        self.assertFalse(laboratorio.ensaio_valido({**ensaio, "description": "In vivo cancer"}, "cancer"))
        self.assertFalse(laboratorio.ensaio_valido({**ensaio, "bao_label": "assay format"}, "cancer"))
        self.assertFalse(laboratorio.ensaio_valido({**ensaio, "description": "In vitro imaging"}, "aging"))

    def test_nome_oficial_ou_codigo_de_pesquisa_sem_marcas(self):
        molecula = {"molecule_chembl_id": "CHEMBL123", "pref_name": "ABC-123",
                    "molecule_synonyms": [
                        {"syn_type": "RESEARCH_CODE", "molecule_synonym": "ABC-123"},
                        {"syn_type": "INN", "molecule_synonym": "nome oficial"},
                        {"syn_type": "TRADE_NAME", "molecule_synonym": "marca"},
                    ]}
        candidato = laboratorio.nome_molecula(molecula)
        self.assertIn("nome oficial", candidato["nomes"])
        self.assertNotIn("marca", candidato["nomes"])
        self.assertEqual("Em investigação", candidato["fase"])
        molecula["max_phase"] = 2
        self.assertEqual("Fase 2", laboratorio.nome_molecula(molecula)["fase"])
        molecula["max_phase"] = 4
        molecula["first_approval"] = 2020
        self.assertEqual("Aprovado", laboratorio.nome_molecula(molecula)["fase"])
        molecula["withdrawn_flag"] = True
        self.assertEqual("Em investigação", laboratorio.nome_molecula(molecula)["fase"])
        molecula["pref_name"] = "marca"
        self.assertNotEqual("marca", laboratorio.nome_molecula(molecula)["nome"])
        molecula["pref_name"] = None
        molecula["molecule_synonyms"] = []
        candidato = laboratorio.nome_molecula(molecula)
        self.assertEqual("CHEMBL123", candidato["nome"])
        self.assertEqual(["CHEMBL123"], candidato["nomes"])

    def test_ficha_nao_inventa_fase_maxima_ou_resultado_clinico(self):
        candidato = {"nome": "ABC-123", "nomes": ["ABC-123", "CHEMBL123"], "chembl": "CHEMBL123", "fase": "Em investigação",
                     "ensaio": "CHEMBL456", "tema": "câncer"}
        ficha = laboratorio.ficha(candidato)
        self.assertEqual("Em investigação", ficha["fase"])
        self.assertEqual("desconhecido", ficha["tipo"])
        self.assertIn("não identifica o estágio máximo", ficha["status"])
        self.assertIn("não comprova eficácia", ficha["evidencia"])
        self.assertEqual(2, len(ficha["fontes"]))

    def test_paginacao_preserva_continuacao_do_ensaio(self):
        estado = {"ensaios": [{"ensaio": "CHEMBL456", "tema": "câncer", "offset": 0}], "fila": []}
        atividade = {"assay_chembl_id": "CHEMBL456", "molecule_chembl_id": "CHEMBL123"}
        molecula = {"molecule_chembl_id": "CHEMBL123", "pref_name": "ABC-123",
                    "molecule_synonyms": [{"syn_type": "RESEARCH_CODE", "molecule_synonym": "ABC-123"}]}
        with patch.object(laboratorio, "pagina", return_value=([atividade], {"next": "continuacao"})), \
             patch.object(laboratorio.coletar_alvos, "pedir", return_value=molecula):
            resultado = laboratorio.examinar_atividades(estado, set())
        self.assertEqual(1, resultado["ensaios"][0]["offset"])
        self.assertEqual("ABC-123", resultado["fila"][0]["nome"])


if __name__ == "__main__":
    unittest.main()
