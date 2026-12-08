import json
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import atualizar, atualizar_dsld, condicoes_pt


class SuplementosTests(unittest.TestCase):
    def test_busca_identifica_todos_os_sinonimos_e_registra_filtros(self):
        grupos = {
            "1": {"id": "1", "nome": "Primeiro", "cat": ["vitamin"],
                  "sin": [f"Alias {i}" for i in range(7)] + ["Identidade conhecida"], "fs": 2},
            "2": {"id": "2", "nome": "Mesmo A", "cat": ["vitamin"], "sin": [], "fs": 2},
            "3": {"id": "3", "nome": "Mesmo-A", "cat": ["vitamin"], "sin": [], "fs": 2},
            "4": {"id": "4", "nome": "Planta", "cat": ["botanical"], "sin": [], "fs": 2},
            "5": {"id": "5", "nome": "Novo", "cat": ["mineral"], "sin": ["sinônimo novo"], "fs": 2},
            "6": {"id": "6", "nome": "Poucos", "cat": ["mineral"], "sin": [], "fs": 2},
        }
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "conflitos.json"
            contagens = {"Novo": {"n": 15}, "Poucos": {"n": 1}}
            with patch.object(atualizar_dsld, "CONFLITOS", caminho), \
                 patch.object(atualizar_dsld, "grupos", return_value=grupos), \
                 patch.object(atualizar_dsld, "catalogo", return_value={atualizar_dsld.chave("Identidade conhecida")}), \
                 patch.object(atualizar_dsld, "preencher", return_value=contagens):
                candidatos = atualizar_dsld.candidatos(10)
            relatorio = json.loads(caminho.read_text(encoding="utf-8"))
            self.assertEqual(["Novo"], [x["nome"] for x in candidatos])
            self.assertEqual({"1", "2", "3"}, {x["id"] for x in relatorio["candidatos"]})
            self.assertEqual(["Identidade conhecida"], relatorio["candidatos"][0]["termos"])
            self.assertEqual({"4", "6"}, {x["id"] for x in relatorio["excluidos_pelos_filtros"]})

    def test_consulta_de_grupos_incompleta_preserva_cache(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "grupos.json"
            caminho.write_text('{"anterior": true}', encoding="utf-8")
            grupo = {"_source": {"groupId": "1", "groupName": "Teste"}}
            with patch.object(atualizar_dsld, "GRUPOS", caminho), \
                 patch.object(atualizar_dsld.time, "time", return_value=caminho.stat().st_mtime + 31 * 86400), \
                 patch.object(atualizar_dsld, "get", side_effect=[{"hits": [grupo]}, {}]):
                with self.assertRaisesRegex(RuntimeError, "incompleta"):
                    atualizar_dsld.grupos()
            self.assertEqual('{"anterior": true}', caminho.read_text(encoding="utf-8"))

    def test_coleta_de_grupos_preserva_sinonimos_completos(self):
        grupo = {"_source": {"groupId": "1", "groupName": "Teste",
                             "synonyms": [f"Sinonimo {i}" for i in range(12)]}}
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "grupos.json"
            respostas = [{"hits": [grupo]}] + [{"hits": []}] * 26
            with patch.object(atualizar_dsld, "GRUPOS", caminho), \
                 patch.object(atualizar_dsld, "get", side_effect=respostas):
                grupos = atualizar_dsld.grupos()
            self.assertEqual(12, len(grupos["1"]["sin"]))
            self.assertEqual(grupos, json.loads(caminho.read_text(encoding="utf-8")))

    def test_falha_de_contagem_nao_usa_valor_antigo_como_atual(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "contagens.json"
            anterior = {"Novo": {"n": 999, "t": 0}}
            caminho.write_text(json.dumps(anterior), encoding="utf-8")
            with patch.object(atualizar_dsld, "CONTAGENS", caminho), \
                 patch.object(atualizar_dsld.time, "time", return_value=31 * 86400), \
                 patch.object(atualizar_dsld, "contagem", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "falharam"):
                    atualizar_dsld.preencher(["Novo"])
            self.assertEqual(anterior, json.loads(caminho.read_text(encoding="utf-8")))

    def test_contagem_indisponivel_nao_e_zero_nem_substitui_relatorio(self):
        for resposta in ({}, {"stats": {}}, {"stats": {"count": None}}, {"stats": {"count": -1}}):
            with self.subTest(resposta=resposta), patch.object(atualizar_dsld, "get", return_value=resposta):
                self.assertIsNone(atualizar_dsld.contagem("exemplo"))
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "conflitos.json"
            caminho.write_text("anterior", encoding="utf-8")
            grupo = {"1": {"id": "1", "nome": "Novo", "cat": ["mineral"], "sin": [], "fs": 1}}
            with patch.object(atualizar_dsld, "CONFLITOS", caminho), \
                 patch.object(atualizar_dsld, "grupos", return_value=grupo), \
                 patch.object(atualizar_dsld, "catalogo", return_value=set()), \
                 patch.object(atualizar_dsld, "preencher", return_value={}):
                with self.assertRaisesRegex(RuntimeError, "Contagem DSLD ausente"):
                    atualizar_dsld.candidatos(10)
            self.assertEqual("anterior", caminho.read_text(encoding="utf-8"))

    def test_construcao_preserva_candidatos_que_obtem_mesmo_nome(self):
        cands = [
            {"id": "1", "nome": "Alfa", "cat": "Vitamina", "sin": ["primeiro"], "fs": 1},
            {"id": "2", "nome": "Beta", "cat": "Vitamina", "sin": ["segundo"], "fs": 1},
        ]
        wiki = {"nome": "Nome comum", "en": "Common name", "texto": "Texto", "url": "https://example.invalid"}
        estudos = {"total": 0, "cond": [], "PHASE1": 0, "PHASE2": 0, "PHASE3": 0}
        with patch.object(atualizar_dsld, "wiki", return_value=wiki), \
             patch.object(atualizar_dsld, "ensaios", return_value=estudos):
            fichas, sem = atualizar_dsld.construir(cands)
        self.assertEqual(2, len(fichas))
        self.assertFalse(sem)
        self.assertEqual(["primeiro", "Common name"], fichas[0]["sinonimos"])
        self.assertIn("grupo 1", fichas[0]["fontes"][0])

    def test_limite_de_importacao_nao_separa_candidatos_com_mesmo_slug(self):
        fichas = [{"nome": "Nome comum", "sinonimos": ["Alias"]},
                  {"nome": "Nome-comum"}, {"nome": "Ativo diferente", "sinonimos": ["Alias"]}]
        with patch.object(atualizar_dsld.sys, "argv", ["atualizar_dsld.py", "--importar", "--limite", "1"]), \
             patch.object(atualizar_dsld, "candidatos", return_value=[1, 2, 3]), \
             patch.object(atualizar_dsld, "relatorio"), \
             patch.object(atualizar_dsld, "construir", return_value=(fichas, [])), \
             patch.object(atualizar_dsld, "importar", return_value=0) as importar:
            self.assertEqual(0, atualizar_dsld.main())
        self.assertEqual(["Nome comum", "Nome-comum", "Ativo diferente"],
                         [f["nome"] for f in importar.call_args.args[0]])

    def test_importacao_registra_candidato_sem_texto_disponivel(self):
        candidato = {"id": "1", "nome": "Exemplo", "sin": ["Alias"], "cat": "Vitamina"}
        with tempfile.TemporaryDirectory() as pasta:
            caminho = pathlib.Path(pasta) / "conflitos.json"
            caminho.write_text('{"candidatos": []}', encoding="utf-8")
            with patch.object(atualizar_dsld, "CONFLITOS", caminho), \
                 patch.object(atualizar_dsld.sys, "argv", ["atualizar_dsld.py", "--importar"]), \
                 patch.object(atualizar_dsld, "candidatos", return_value=[candidato]), \
                 patch.object(atualizar_dsld, "relatorio"), \
                 patch.object(atualizar_dsld, "wiki", return_value=None), \
                 patch.object(atualizar_dsld, "importar", return_value=0):
                self.assertEqual(0, atualizar_dsld.main())
            relatorio = json.loads(caminho.read_text(encoding="utf-8"))
            self.assertEqual([candidato], relatorio["sem_texto_ou_consulta_indisponivel"])

    def test_categoria_e_contagem_nao_comprovam_aprovacao_ou_fase(self):
        for categoria in ("Vitamina", "Mineral", "Suplemento e metabólito"):
            for dados in ({"total": 0, "PHASE1": 0, "PHASE2": 0, "PHASE3": 0},
                          {"total": 3, "PHASE1": 1, "PHASE2": 0, "PHASE3": 1}):
                with self.subTest(categoria=categoria, dados=dados):
                    self.assertEqual("Não classificado", atualizar_dsld.fase_de(categoria, dados))

    def test_fichas_historicas_nao_sustentadas_pela_busca_ficam_sem_classificacao(self):
        catalogo = {nome: fase for nome, fase, _ in atualizar.catalogo()}
        self.assertEqual("Não classificado", catalogo["Crocetina"])
        self.assertEqual("Não classificado", catalogo["Benfotiamina"])
        self.assertEqual("Não classificado", catalogo["Alfa-Caroteno"])

    def test_condicoes_equivalentes_sao_contadas_uma_vez_por_estudo(self):
        resposta = {"totalCount": 2, "studies": [
            {"protocolSection": {"conditionsModule": {"conditions": [
                "Type 2 Diabetes", "Type 2 Diabetes Mellitus", "Obesity"]}}},
            {"protocolSection": {"conditionsModule": {"conditions": ["Type 2 Diabetes"]}}},
        ]}
        with patch.object(atualizar_dsld, "get", side_effect=[resposta, {"totalCount": 0},
                                                               {"totalCount": 0}, {"totalCount": 0}]):
            dados = atualizar_dsld.ensaios("example")
        self.assertIn(["Diabetes tipo 2", 2], dados["cond"])
        self.assertIn(["Obesidade", 1], dados["cond"])
        self.assertIn("até 100 registros", atualizar_dsld.txt_cond(dados))

    def test_contagens_antigas_sem_ids_nao_sao_somadas(self):
        resultado = condicoes_pt.traduzir_lista([("Type 2 Diabetes", 2), ("Type 2 Diabetes Mellitus", 3)])
        self.assertEqual([("Diabetes tipo 2 [Type 2 Diabetes Mellitus]", 3),
                          ("Diabetes tipo 2 [Type 2 Diabetes]", 2)], resultado)

    def test_falha_na_busca_ou_na_contagem_de_fase_interrompe_importacao(self):
        respostas = ({}, {"totalCount": 1}, {"totalCount": 1, "studies": []})
        for resposta in respostas:
            with self.subTest(resposta=resposta), patch.object(atualizar_dsld, "get", return_value=resposta):
                with self.assertRaisesRegex(RuntimeError, "estudos"):
                    atualizar_dsld.ensaios("example")
        resposta = {"totalCount": 1, "studies": [{"protocolSection": {}}]}
        with patch.object(atualizar_dsld, "get", side_effect=[resposta, {}]):
            with self.assertRaisesRegex(RuntimeError, "incompleta"):
                atualizar_dsld.ensaios("example")

    def test_falha_de_validacao_preserva_lotes_e_restaura_catalogo(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = pathlib.Path(pasta)
            ferramentas = raiz / "tools"
            novos = ferramentas / "novos"
            novos.mkdir(parents=True)
            (raiz / "dados").mkdir()
            catalogo = raiz / "dados" / "data.js"
            catalogo.write_text("catalogo anterior", encoding="utf-8")
            marcador = novos / "_mesclados.json"
            marcador.write_text('["anterior"]', encoding="utf-8")
            lote = novos / "novos_dsld_20261207.py"
            lote.write_text("lote anterior", encoding="utf-8")

            def mesclar(*args, **kwargs):
                catalogo.write_text("catalogo alterado", encoding="utf-8")
                marcador.write_text('["alterado"]', encoding="utf-8")
                return SimpleNamespace(returncode=1, stdout="erro")

            with patch.object(atualizar_dsld, "RAIZ", raiz), \
                 patch.object(atualizar_dsld, "TOOLS", ferramentas), \
                 patch.object(atualizar_dsld, "NOVOS", novos), \
                 patch.object(atualizar_dsld.time, "strftime", return_value="20261207"), \
                 patch.object(atualizar_dsld.atualizar_chembl, "ARQ", ["dados/data.js"]), \
                 patch.object(atualizar_dsld.atualizar_chembl, "contar", side_effect=[1, 2]), \
                 patch.object(atualizar_dsld.subprocess, "run", side_effect=mesclar):
                rc = atualizar_dsld.importar([{"nome": "Exemplo", "fase": "Não classificado"}], [], False)
            self.assertEqual(1, rc)
            self.assertEqual("catalogo anterior", catalogo.read_text(encoding="utf-8"))
            self.assertEqual(["anterior"], json.loads(marcador.read_text(encoding="utf-8")))
            self.assertEqual("lote anterior", lote.read_text(encoding="utf-8"))
            self.assertIn("Exemplo", (novos / "novos_dsld_20261207_2.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
