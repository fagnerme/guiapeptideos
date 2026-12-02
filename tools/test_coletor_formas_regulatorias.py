import json
import io
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import coletar_formas_regulatorias as coletor


FORMA = {"ingles": "Testosterone Cypionate", "nomes": ["Testosterone Cypionate", "Cipionato de Testosterona"]}


def fda_resultado(ingredientes, marketing="Prescription", total=1):
    return {"meta": {"results": {"total": total}}, "results": [{
        "products": [{"brand_name": "Exemplo", "marketing_status": marketing, "dosage_form": "INJECTABLE",
                      "route": "INJECTION", "active_ingredients": [{"name": nome, "strength": "100MG/ML"} for nome in ingredientes]}],
        "submissions": [{"submission_status": "AP", "submission_type": "ORIG", "submission_status_date": "19790725"}],
    }]}


class ColetorFormas(unittest.TestCase):
    def test_fda_exige_forma_exata_e_produto_individual(self):
        with patch.object(coletor.atualizar, "get", return_value=fda_resultado(["Testosterone Cypionate"])):
            resultado = coletor.coletar_fda(FORMA)
        self.assertEqual("autorizado", resultado["situacao"])
        self.assertEqual("1979-07-25", resultado["desde"])
        self.assertIn("INJECTION", resultado["registros"][0])

        with patch.object(coletor.atualizar, "get", return_value=fda_resultado(["Testosterone"])):
            self.assertEqual("sem_registro", coletor.coletar_fda(FORMA)["situacao"])
        with patch.object(coletor.atualizar, "get", return_value=fda_resultado(["Testosterone Cypionate", "Outro"])):
            self.assertEqual("consulta_parcial", coletor.coletar_fda(FORMA)["situacao"])
        with patch.object(coletor.atualizar, "get", return_value=fda_resultado(["Testosterone Cypionate"], marketing="Discontinued")):
            self.assertEqual("consulta_parcial", coletor.coletar_fda(FORMA)["situacao"])
        with patch.object(coletor.atualizar, "get", return_value=fda_resultado(["Testosterone"], total=101)):
            self.assertEqual("consulta_parcial", coletor.coletar_fda(FORMA)["situacao"])
        incompleto = fda_resultado(["Testosterone Cypionate"])
        incompleto["results"][0]["products"][0]["active_ingredients"] = []
        with patch.object(coletor.atualizar, "get", return_value=incompleto):
            self.assertEqual("consulta_parcial", coletor.coletar_fda(FORMA)["situacao"])

    def test_ema_distingue_forma_ativo_base_e_estados(self):
        base = [
            {"category": "Human", "active_substance": "testosterone", "medicine_status": "Authorised", "name_of_medicine": "Base"},
            {"category": "Human", "active_substance": "testosterone cypionate", "medicine_status": "Under evaluation", "name_of_medicine": "Forma"},
        ]
        indice = coletor.indice_ema(base)
        self.assertEqual("consulta_parcial", coletor.coletar_ema(FORMA, indice)["situacao"])
        self.assertEqual("sem_registro", coletor.coletar_ema({"ingles": "Testosterone Propionate"}, indice)["situacao"])
        base[1]["medicine_status"] = "Withdrawn"
        self.assertEqual("retirado", coletor.coletar_ema(FORMA, coletor.indice_ema(base))["situacao"])

    def test_canada_nao_atribui_associacao_ao_ester(self):
        ingrediente = [{"drug_code": 10, "ingredient_name": "TESTOSTERONE CYPIONATE"}]
        produto = {"class_name": "Human", "number_of_ais": "2", "brand_name": "Associação"}
        estado = {"status": "Marketed"}
        with patch.object(coletor.atualizar, "get", side_effect=[ingrediente, produto, estado]):
            self.assertEqual("consulta_parcial", coletor.coletar_canada(FORMA)["situacao"])
        with patch.object(coletor.atualizar, "get", side_effect=[ingrediente, coletor.atualizar.FALHA, estado]):
            self.assertIs(coletor.atualizar.FALHA, coletor.coletar_canada(FORMA))

    def test_erro_preserva_ultimo_resultado_e_data(self):
        anterior = {"situacao": "autorizado", "verificadoEm": "2026-01-01", "registros": ["Produto"]}
        falha = coletor.falha(anterior)
        self.assertEqual("falha", falha["situacao"])
        self.assertEqual(anterior, falha["ultimo"])
        self.assertEqual(anterior, coletor.falha(falha)["ultimo"])
        parcial = coletor.registrar({"situacao": "consulta_parcial", "verificadoEm": "2026-02-01"}, anterior)
        self.assertEqual(anterior, parcial["ultimo"])
        self.assertEqual(anterior, coletor.falha(parcial)["ultimo"])

    def test_descricoes_compactadas_preservam_historico(self):
        anterior = {"situacao": "autorizado", "detalhe": "Fonte oficial"}
        dados = {"formas": {"CHEMBL1": {
            "fda": {"situacao": "falha", "ultimo": anterior},
            "ema": {"situacao": "sem_registro", "detalhe": "Fonte oficial"},
        }}}
        compacto = coletor.compactar_descricoes(dados)
        self.assertEqual(["Fonte oficial"], compacto["detalhes"])
        expandido = coletor.expandir_descricoes(compacto)
        self.assertEqual("Fonte oficial", expandido["formas"]["CHEMBL1"]["fda"]["ultimo"]["detalhe"])
        self.assertEqual("Fonte oficial", expandido["formas"]["CHEMBL1"]["ema"]["detalhe"])

    def test_anvisa_nao_remove_qualificador_da_forma(self):
        conteudo = ("NO_PRODUTO;NU_REGISTRO_PRODUTO;VALIDADE_SITUACAO;SUBSTANCIAS_MEDICAMENTOS\n"
                    "Produto;123;Válido;Nome\n").encode("cp1252")
        with patch.object(coletor.atualizar.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(conteudo)):
            dados = coletor.atualizar.coletar_anvisa([("Nome (sal)", "", "Nome (sal)")], exato=True)
        self.assertEqual("sem_registro", dados["nome-sal"]["situacao"])

    def test_ambiguidade_de_nome_interrompe_coleta(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = pathlib.Path(pasta) / "medicamentos.js"
            itens = [{"c": "CHEMBL1", "g": "ativo", "e": "Mesma forma"},
                     {"c": "CHEMBL2", "g": "ativo", "e": "MESMA FORMA"}]
            arquivo.write_text("const MEDICAMENTOS = " + json.dumps({"itens": itens}) + ";", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ambíguo"):
                coletor.catalogo_formas(arquivo)

    def test_execucao_em_lotes_preserva_estado_na_falha(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            (raiz / "dados").mkdir()
            catalogo = {"itens": [
                {"c": "CHEMBL1", "g": "ativo", "e": "Forma A", "pn": "Forma A"},
                {"c": "CHEMBL2", "g": "ativo", "e": "Forma B", "pn": "Forma B"},
            ]}
            (raiz / "dados" / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(catalogo) + ";", encoding="utf-8")
            saida = raiz / "dados" / "aprovacoes-formas.js"
            consulta = {"situacao": "autorizado", "verificadoEm": "2026-01-01"}
            with patch.object(coletor, "RAIZ", raiz), patch.object(coletor, "SAIDA", saida), \
                 patch.object(coletor, "coletar_anvisa", side_effect=lambda formas: {x: consulta for x in formas}), \
                 patch.object(coletor.atualizar, "ema_base", return_value=[]), \
                 patch.object(coletor, "coletar_fda", return_value=consulta), \
                 patch.object(coletor, "coletar_canada", return_value=consulta):
                coletor.executar(1)
                dados = coletor.ler_constante(saida, coletor.PREFIXO)["formas"]
                self.assertIn("fda", dados["CHEMBL1"])
                self.assertNotIn("fda", dados["CHEMBL2"])
                coletor.executar(1)
                dados = coletor.ler_constante(saida, coletor.PREFIXO)["formas"]
                self.assertIn("fda", dados["CHEMBL2"])
            with patch.object(coletor, "RAIZ", raiz), patch.object(coletor, "SAIDA", saida), \
                 patch.object(coletor, "coletar_anvisa", side_effect=ValueError("erro")), \
                 patch.object(coletor.atualizar, "ema_base", return_value=coletor.atualizar.FALHA), \
                 patch.object(coletor, "coletar_fda", return_value=coletor.atualizar.FALHA), \
                 patch.object(coletor, "coletar_canada", return_value=coletor.atualizar.FALHA):
                coletor.executar(1, ["CHEMBL1"])
            dados = coletor.ler_constante(saida, coletor.PREFIXO)["formas"]
            self.assertEqual("falha", dados["CHEMBL1"]["fda"]["situacao"])
            self.assertEqual(consulta, dados["CHEMBL1"]["fda"]["ultimo"])
            self.assertEqual("autorizado", dados["CHEMBL2"]["fda"]["situacao"])


if __name__ == "__main__":
    unittest.main()
