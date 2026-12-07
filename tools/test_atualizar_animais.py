import unittest
from unittest.mock import patch

from tools import atualizar_animais as animais


class BuscaAnimais(unittest.TestCase):
    def test_somente_ensaio_no_animal_inteiro_com_tema_confirmado(self):
        ensaio = {"assay_chembl_id": "CHEMBL785689", "bao_label": "organism-based format",
                  "assay_organism": "Rattus norvegicus",
                  "description": "Minimum effective dose for 10-day antiobesity test in rat"}
        self.assertTrue(animais.ensaio_valido(ensaio, "obesity"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "bao_label": "cell-based format"}, "obesity"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "assay_organism": "Homo sapiens"}, "obesity"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "description": "In vitro obesity assay in rat cells"}, "obesity"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "description": "Ex vivo obesity study in rat tissue"}, "obesity"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "description": "Obesity test in mice"}, "obesity"))
        self.assertFalse(animais.ensaio_valido(ensaio, "cancer"))

    def test_in_vivo_deve_ter_animal_identificado(self):
        ensaio = {"assay_chembl_id": "CHEMBL1", "bao_label": "organism-based format",
                  "assay_organism": "Mus musculus", "description": "In vivo cancer model"}
        self.assertTrue(animais.ensaio_valido(ensaio, "cancer"))
        self.assertFalse(animais.ensaio_valido({**ensaio, "assay_organism": None}, "cancer"))

    def test_ficha_preserva_fase_mais_avancada_e_fonte_animal(self):
        candidato = {"nome": "ABC-123", "nomes": ["ABC-123", "CHEMBL123"], "chembl": "CHEMBL123",
                     "fase": "Fase 2", "ensaio": "CHEMBL456", "tema": "metabolismo e obesidade",
                     "organismo": "Rattus norvegicus"}
        ficha = animais.ficha(candidato)
        self.assertEqual("Fase 2", ficha["fase"])
        self.assertEqual("chembl_animais", ficha["auto"])
        self.assertIn("Rattus norvegicus", ficha["evidencia"])
        self.assertIn("não comprova eficácia", ficha["evidencia"])
        self.assertIn("CHEMBL456", ficha["fontes"][0])

    def test_coleta_reaproveitada_preserva_especie(self):
        ensaio = {"assay_chembl_id": "CHEMBL456", "bao_label": "organism-based format",
                  "assay_organism": "Rattus norvegicus",
                  "description": "In vivo obesity study in rat"}
        estado = {"offsets": {}, "ensaios": [], "fila": []}
        with patch.object(animais.laboratorio, "TEMAS", {"metabolismo": "obesity"}), \
             patch.object(animais.laboratorio, "pagina", return_value=([ensaio], {"next": None})):
            resultado = animais.laboratorio.buscar_ensaios(estado, animais.ensaio_valido)
        self.assertEqual("Rattus norvegicus", resultado["ensaios"][0]["organismo"])


if __name__ == "__main__":
    unittest.main()
