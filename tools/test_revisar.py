import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from tools import revisar
from tools.atualizar import ler_fila_revisao


class RevisaoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raiz = pathlib.Path(self.temp.name)
        (self.raiz / "dados").mkdir()
        (self.raiz / "tools").mkdir()
        (self.raiz / "tools" / "_pep.json").write_text(
            json.dumps({"P": [{"nome": "Substância A"}, {"nome": "Substância B"}]}),
            encoding="utf-8"
        )
        self.rev = self.raiz / "dados" / "revisoes.js"
        self.pend = self.raiz / "dados" / "revisao-pendente.js"
        self.rev.write_text('const REVISOES = {};\n', encoding="utf-8")
        self.pend.write_text(
            'const REVISAO_PENDENTE = {"substancia-a": [{"tipo": "seguranca"}],'
            ' "substancia-b": [{"tipo": "estudos"}]};\n', encoding="utf-8"
        )
        self.patch_raiz = patch.object(revisar, "raiz", self.raiz)
        self.patch_raiz.start()
        self.addCleanup(self.patch_raiz.stop)

    def executar_erro(self, argumentos):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            revisar.main(argumentos)

    def test_revisao_invalida_nao_altera_registros(self):
        original = (self.rev.read_bytes(), self.pend.read_bytes())
        self.executar_erro(["nome-inexistente", "--por", "Profissional de teste"])
        self.executar_erro(["substancia-a", "--por", "   "])
        self.executar_erro(["--todos", "--por", "Profissional de teste"])
        self.assertEqual(original, (self.rev.read_bytes(), self.pend.read_bytes()))

    def test_arquivo_malformado_nao_e_substituido_por_vazio(self):
        self.pend.write_text("const REVISAO_PENDENTE = quebrado;", encoding="utf-8")
        original = (self.rev.read_bytes(), self.pend.read_bytes())
        with self.assertRaisesRegex(ValueError, "declaração REVISAO_PENDENTE inválida"):
            revisar.main(["substancia-a", "--por", "Profissional de teste"])
        with self.assertRaisesRegex(ValueError, "fila de revisão inválida"):
            ler_fila_revisao(self.pend)
        self.assertEqual(original, (self.rev.read_bytes(), self.pend.read_bytes()))

    def test_coletor_recusa_formato_invalido_de_sinais(self):
        self.pend.write_text('const REVISAO_PENDENTE = {"substancia-a": "invalido"};', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "formato dos sinais"):
            ler_fila_revisao(self.pend)
        with self.assertRaisesRegex(ValueError, "formato dos sinais"):
            revisar.main(["substancia-a", "--por", "Profissional de teste"])

    def test_revisao_registra_apenas_a_ficha_e_remove_seus_sinais(self):
        revisar.main(["substancia-a", "--por", "Profissional de teste"])
        self.assertEqual("Profissional de teste", revisar.ler("revisoes.js", "REVISOES")["substancia-a"]["por"])
        self.assertEqual(["substancia-b"], list(revisar.ler("revisao-pendente.js", "REVISAO_PENDENTE")))

    def test_limpar_sinais_nao_registra_revisao(self):
        revisar.main(["substancia-a", "--limpar-sinais"])
        self.assertEqual({}, revisar.ler("revisoes.js", "REVISOES"))
        self.assertEqual(["substancia-b"], list(revisar.ler("revisao-pendente.js", "REVISAO_PENDENTE")))


if __name__ == "__main__":
    unittest.main()
