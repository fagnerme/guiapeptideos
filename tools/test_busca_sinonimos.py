import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.gerar_fichas import SCRIPTS, achar_edge


RAIZ = Path(__file__).resolve().parent.parent


class BuscaSinonimos(unittest.TestCase):
    def test_busca_compartilhada_reconhece_sinonimo_importado_e_nome_em_ingles(self):
        navegador = achar_edge()
        if not navegador:
            self.skipTest("Navegador necessário para testar a busca JavaScript")
        scripts = "".join(
            '<script src="%s"></script>' % (RAIZ / caminho).as_uri()
            for caminho in SCRIPTS
        )
        pagina = """<!doctype html><meta charset="UTF-8"><pre id="saida"></pre>""" + scripts + """
<script>
try {
  SINONIMOS_AUTO["cbl-514"] = ["TESTE-ALIAS-987"];
  const cbl = porSlug("cbl-514");
  const semaglutida = porSlug("semaglutida");
  const tematica = porSlug("mar001");
  const animal = porSlug("chembl353640");
  const laboratorio = porSlug("chembl17584");
  document.getElementById("saida").textContent = JSON.stringify({
    alias: casaBusca(cbl, "teste alias 987", false, false),
    ingles: casaBusca(semaglutida, "semaglutide", false, false),
    codigo: casaBusca(semaglutida, "NN-9535", false, false),
    tema: casaBusca(tematica, "metabolismo", true, false),
    tipo: chaveTipo(tematica),
    origem: origemDe(tematica).rotulo,
    animal: casaBusca(animal, "animais", true, false),
    origemAnimal: origemDe(animal).rotulo,
    tipoAnimal: chaveTipo(animal),
    laboratorio: casaBusca(laboratorio, "in vitro", true, false),
    origemLaboratorio: origemDe(laboratorio).rotulo,
    fonteAnimal: linkFonte(animal.fontes[0]).includes('href="https://www.ebi.ac.uk/chembl/assay_report_card/CHEMBL666832/"'),
    outro: casaBusca(semaglutida, "teste alias 987", false, false)
  });
} catch (erro) {
  document.getElementById("saida").textContent = JSON.stringify({erro: String(erro)});
}
</script>"""
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "teste.html"
            arquivo.write_text(pagina, encoding="utf-8")
            resultado = subprocess.run(
                [navegador, "--headless=new", "--no-sandbox", "--disable-gpu",
                 "--disable-dev-shm-usage", f"--user-data-dir={Path(tmp) / 'perfil'}",
                 "--dump-dom", arquivo.as_uri()],
                capture_output=True, timeout=90, check=True,
            )
        saida = resultado.stdout.decode("utf-8", "replace")
        achado = re.search(r'<pre id="saida">(.*?)</pre>', saida, re.S)
        self.assertIsNotNone(achado, resultado.stderr.decode("utf-8", "replace")[-500:])
        dados = json.loads(html.unescape(achado.group(1)))
        self.assertEqual({"alias": True, "ingles": True, "codigo": True, "tema": True,
                          "tipo": "desconhecido", "origem": "Base de dados: ClinicalTrials.gov",
                          "animal": True, "origemAnimal": "Base de dados: ChEMBL (estudo em animais)",
                          "tipoAnimal": "desconhecido",
                          "laboratorio": True, "origemLaboratorio": "Base de dados: ChEMBL (ensaio celular)",
                          "fonteAnimal": True,
                          "outro": False}, dados)


if __name__ == "__main__":
    unittest.main()
