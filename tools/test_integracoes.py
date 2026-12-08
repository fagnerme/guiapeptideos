"""Testes de interação das páginas de medicamentos e da calculadora."""
import functools
import http.server
import json
import pathlib
import re
import threading
import unittest
from datetime import datetime, timedelta, timezone

from playwright.sync_api import Error, sync_playwright
from tools.gerar_fichas import html_dados_embutidos, html_formas_relacionadas


RAIZ = pathlib.Path(__file__).resolve().parent.parent


class Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Integracoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Silencioso, directory=str(RAIZ))
        )
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.servidor.server_port}/"
        cls.playwright = sync_playwright().start()
        try:
            cls.navegador = cls.playwright.chromium.launch()
        except Error as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            cls.navegador = cls.playwright.chromium.launch(channel="msedge")

    @classmethod
    def tearDownClass(cls):
        cls.navegador.close()
        cls.playwright.stop()
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        self.ctx = self.navegador.new_context(
            viewport={"width": 390, "height": 800}, service_workers="block", bypass_csp=True
        )
        self.pg = self.ctx.new_page()
        self.pg.goto(self.base + "404.html")
        self.pg.evaluate("""() => {
            localStorage.setItem('onb_v1', '1');
            localStorage.setItem('consent-ads', 'nao');
            sessionStorage.setItem('apoio_exibido_v1', '1');
        }""")

    def tearDown(self):
        self.ctx.close()

    def test_ipamorelina_e_cjc_tem_fichas_separadas_e_endereco_antigo_seguro(self):
        casos = (
            ("ipamorelina", "Ipamorelina", "receptor de grelina", "fichas/cjc-1295-com-dac.html"),
            ("cjc-1295-com-dac", "CJC-1295 com DAC", "albumina", "fichas/cjc-1295-sem-dac.html"),
            ("cjc-1295-sem-dac", "CJC-1295 sem DAC", "não podem ser atribuídos", "fichas/cjc-1295-com-dac.html"),
        )
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for slug, nome, trecho, relacionado in casos:
                with self.subTest(slug=slug):
                    estatica.goto(self.base + f"fichas/{slug}.html")
                    self.pg.goto(self.base + f"peptideo.html?p={slug}")
                    self.pg.wait_for_url(f"**/fichas/{slug}.html")
                    for pagina in (estatica, self.pg):
                        corpo = pagina.locator(".pagina-pep")
                        self.assertIn(nome, corpo.inner_text())
                        self.assertIn(trecho, corpo.text_content())
                        self.assertGreaterEqual(corpo.locator(f'a[href="{relacionado}"]').count(), 1)
                        if slug.startswith("cjc-1295"):
                            self.assertIn("coleta automática está suspensa", corpo.text_content())
                            self.assertGreaterEqual(corpo.locator('a[href="https://www.fda.gov/media/183583/download"]').count(), 1)
            for pagina in (estatica, self.pg):
                pagina.goto(self.base + "fichas/ipamorelina-cjc-1295.html")
                corpo = pagina.locator(".pagina-pep")
                self.assertIn("endereço antigo", corpo.inner_text().lower())
                for slug in ("ipamorelina", "cjc-1295-com-dac", "cjc-1295-sem-dac"):
                    self.assertGreaterEqual(corpo.locator(f'a[href="fichas/{slug}.html"]').count(), 1)
                self.assertNotIn("NCT01280344", corpo.text_content())
                self.assertNotIn("Estrutura molecular", corpo.text_content())
        finally:
            sem_js.close()

    def test_dados_moleculares_de_ipamorelina_nao_sao_atribuidos_a_cjc(self):
        pagina = self.ctx.new_page()
        pagina.add_script_tag(url=self.base + "dados/moleculas.js")
        presentes = pagina.evaluate("""() => Object.keys(MOLECULAS).filter(
            id => id.includes('ipamorelina') || id.includes('cjc-1295')
        )""")
        self.assertEqual(["ipamorelina"], presentes)

    def test_ficha_estatica_carrega_apenas_seus_sinais_de_revisao(self):
        requests = []
        self.pg.on("request", lambda request: requests.append(request.url))
        self.pg.goto(self.base + "fichas/semaglutida.html")
        sinais = self.pg.evaluate("() => sinaisDaFicha(porSlug('semaglutida'))")
        fonte = (RAIZ / "dados" / "revisao-pendente.js").read_text(encoding="utf-8")
        todos = json.loads(re.search(r"const REVISAO_PENDENTE\s*=\s*(\{.*\})\s*;\s*$", fonte, re.S).group(1))
        self.assertEqual(todos["semaglutida"], sinais)
        self.assertTrue(sinais)
        self.assertFalse(any(url.endswith("/dados/revisao-pendente.js") for url in requests))
        self.assertIn("Novidades nas fontes", self.pg.locator(".pagina-pep").inner_text())

    def test_cbl_514_tem_ficha_localizada_e_evidencia_contextualizada(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for pagina in (estatica, self.pg):
                resposta = pagina.goto(self.base + "fichas/cbl-514.html")
                self.assertEqual(200, resposta.status)
                conteudo = pagina.locator(".pagina-pep")
                texto = conteudo.text_content()
                self.assertIn("23 de 30", texto)
                self.assertIn("7 de 37", texto)
                self.assertIn("parte dos participantes", texto)
                self.assertIn("não é um peptídeo", texto)
                self.assertGreaterEqual(conteudo.locator('a[href="https://doi.org/10.1093/asj/sjag092"]').count(), 1)
            self.assertEqual("farmaco", self.pg.evaluate("() => chaveTipo(porSlug('cbl-514'))"))
            self.pg.goto(self.base + "buscar.html?q=CBL-514")
            self.assertGreaterEqual(self.pg.get_by_role("link", name="CBL-514", exact=True).count(), 1)
        finally:
            sem_js.close()

    def test_sinonimos_de_b3_e_formas_relacionadas_nao_sao_fundidos(self):
        self.pg.goto(self.base + "fichas/niacinamida.html")
        dados = self.pg.evaluate("""() => ({
            niacinamida: buscaNome(porSlug('niacinamida')),
            niacina: buscaNome(porSlug('niacina-vitamina-b3')),
            termo: termoEn('Niacinamida'),
            seloAprovado: seloDe({fase: 'Aprovado', evidencia: 'Alta'}).rotulo,
            seloPre: seloDe({fase: 'In vitro', evidencia: ''}).rotulo
        })""")
        self.assertIn("nicotinamida", dados["niacinamida"])
        self.assertIn("nicotinamide", dados["niacinamida"])
        self.assertIn("vitamin b3", dados["niacina"])
        self.assertNotIn("vitamin b3", dados["niacinamida"])
        self.assertEqual("nicotinamide", dados["termo"])
        self.assertEqual("Aprovação indicada no catálogo", dados["seloAprovado"])
        self.assertNotIn("Sem comprovação em humanos", dados["seloPre"])
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for pagina in (estatica, self.pg):
                for origem, destino in (("niacinamida", "niacina-vitamina-b3"),
                                        ("niacina-vitamina-b3", "niacinamida")):
                    pagina.goto(self.base + f"fichas/{origem}.html")
                    secao = pagina.locator(".pagina-pep section").filter(
                        has=pagina.get_by_role("heading", name="Fichas relacionadas")
                    )
                    self.assertGreaterEqual(secao.locator(f'a[href="fichas/{destino}.html"]').count(), 1)
                    self.assertIn("distinta", secao.text_content().lower())
        finally:
            sem_js.close()

    def test_suplemento_sem_classificacao_nao_exibe_fase_animal_ou_aprovacao(self):
        self.pg.goto(self.base + "fichas/crocetina.html")
        dados = self.pg.evaluate("""() => ({
            fase: porSlug('crocetina').fase,
            selo: seloDe(porSlug('crocetina')).rotulo,
            filtro: FASES.includes('Não classificado')
        })""")
        self.assertEqual("Não classificado", dados["fase"])
        self.assertEqual("Nível não classificado", dados["selo"])
        self.assertTrue(dados["filtro"])
        texto = self.pg.locator(".pagina-pep").text_content()
        self.assertIn("Classificação automática anterior não validada", texto)
        self.assertIn("correspondência com este ativo não foi confirmada", texto)

    def test_comparacoes_antigas_de_benfotiamina_permanecem_acessiveis(self):
        for outro in ("biotina-vitamina-b7", "riboflavina-vitamina-b2", "vitamina-b5-acido-pantotenico"):
            with self.subTest(outro=outro):
                resposta = self.pg.goto(self.base + f"comparar/benfotiamina-vs-{outro}.html")
                self.assertEqual(200, resposta.status)
                self.assertIn("Não classificado", self.pg.locator(".pagina-pep").text_content())

    def test_ganirelix_e_ganirrelix_tem_identidade_esclarecida_sem_perder_enderecos(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            pagina = sem_js.new_page()
            for origem, destino in (("ganirrelix", "ganirelix"), ("ganirelix", "ganirrelix")):
                resposta = pagina.goto(self.base + f"fichas/{origem}.html")
                self.assertEqual(200, resposta.status)
                secao = pagina.locator(".pagina-pep section").filter(
                    has=pagina.get_by_role("heading", name="Fichas relacionadas")
                )
                self.assertGreaterEqual(secao.locator(f'a[href="fichas/{destino}.html"]').count(), 1)
                self.assertIn("mesmo ativo", secao.text_content().lower())
                self.assertIn("organon.com/brazil", pagina.locator(".pagina-pep").text_content())
                self.assertIn("ema.europa.eu", pagina.locator(".pagina-pep").text_content())
        finally:
            sem_js.close()

    def test_busca_agrupa_grafias_confirmadas_sem_apagar_enderecos(self):
        for termo in ("ganirrelix", "ganirelix"):
            with self.subTest(termo=termo):
                self.pg.goto(self.base + f"buscar.html?q={termo}")
                secao = self.pg.locator("#resultados > section").filter(
                    has=self.pg.get_by_role("heading", name="Substâncias", exact=False)
                )
                self.assertEqual(1, secao.locator('a[href="fichas/ganirrelix.html"]').count())
                self.assertEqual(0, secao.locator('a[href="fichas/ganirelix.html"]').count())

    def test_consolidacao_preserva_registros_favoritos_e_protocolos(self):
        self.pg.evaluate("""() => {
            localStorage.setItem('favoritos', JSON.stringify(['ganirelix']));
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{slug: 'ganirelix'}]));
        }""")
        for origem in ("ganirrelix", "ganirelix"):
            self.pg.goto(self.base + f"fichas/{origem}.html")
            secao = self.pg.locator("section").filter(
                has=self.pg.get_by_role("heading", name="Registros de identidade consolidada")
            )
            self.assertEqual(2, secao.locator("details").count())
            for nome in ("Ganirrelix", "Ganirelix"):
                resumo = secao.locator("summary").filter(has_text=nome)
                self.assertEqual(1, resumo.count())
                resumo.click()
                self.assertGreaterEqual(secao.get_by_role("link", name=f"Abrir registro original de {nome}").count(), 1)
                self.assertIn("Riscos:", resumo.locator("..").inner_text())
        self.pg.goto(self.base + "index.html")
        self.pg.locator("#busca").fill("ganir")
        self.assertEqual(1, self.pg.locator("#lista #ganirrelix, #lista #ganirelix").count())
        self.pg.evaluate("""() => {
            const filtro = document.getElementById('so-fav');
            filtro.checked = true;
            filtro.dispatchEvent(new Event('change'));
        }""")
        self.assertEqual(1, self.pg.locator("#lista #ganirelix").count())
        self.assertEqual(["ganirelix"], self.pg.evaluate("() => JSON.parse(localStorage.getItem('favoritos'))"))
        self.assertEqual([{"slug": "ganirelix"}],
                         self.pg.evaluate("() => JSON.parse(localStorage.getItem('meus_protocolos_v1'))"))
        identidade = self.pg.evaluate("""() => {
            const original = porSlug('ganirrelix');
            const antes = identidadeConfirmada(original);
            PEPTIDES.push({...original});
            const ambiguo = identidadeConfirmada(original);
            PEPTIDES.pop();
            return {antes, ambiguo};
        }""")
        self.assertEqual({"antes": "ganirrelix", "ambiguo": None}, identidade)

    def test_consolidacao_estatica_funciona_sem_javascript(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            pagina = sem_js.new_page()
            pagina.goto(self.base + "fichas/ganirrelix.html")
            secao = pagina.locator("section").filter(
                has=pagina.get_by_role("heading", name="Registros de identidade consolidada")
            )
            self.assertEqual(2, secao.locator("details").count())
            self.assertEqual(1, secao.locator('a[href="fichas/ganirelix.html"]').count())
        finally:
            sem_js.close()

    def test_identidade_automatica_tem_fontes_e_registros_separados(self):
        for origem in ("interferon-2b", "interferon-alfa-2b"):
            self.pg.goto(self.base + f"fichas/{origem}.html")
            secao = self.pg.locator("section").filter(
                has=self.pg.get_by_role("heading", name="Registros de identidade consolidada")
            )
            self.assertEqual(2, secao.locator("details").count())
            fonte = secao.get_by_role("link", name="Identidade verificada no ChEMBL")
            self.assertEqual(1, fonte.count())
            self.assertIn("CHEMBL1201558", fonte.get_attribute("href"))
            self.assertEqual("interferon-2b", self.pg.evaluate(
                "() => identidadeConfirmada(porSlug('interferon-alfa-2b'))"))

    def test_interferons_de_nome_truncado_identificam_subtipos_na_fonte(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            pagina = sem_js.new_page()
            for slug, nome, chembl in (
                ("interferon-2b", "interferon alfa-2b", "CHEMBL1201558"),
                ("peginterferon-2a", "peginterferon alfa-2a", "CHEMBL1201560"),
            ):
                with self.subTest(slug=slug):
                    self.assertEqual(200, pagina.goto(self.base + f"fichas/{slug}.html").status)
                    texto = pagina.locator(".pagina-pep").text_content()
                    self.assertIn("Nome incompleto", texto)
                    self.assertIn(nome, texto)
                    self.assertIn(chembl, texto)
        finally:
            sem_js.close()

    def test_fichas_de_ghrp_e_igf_relacionadas_em_ambos_os_sentidos(self):
        grupos = (
            ("ghrp-2-pralmorelina", "ghrp-6", "hexarelina", "ipamorelina"),
            ("igf-1-lr3", "igf-1-des-1-3", "des-1-3-igf-1", "mecasermina-igf-1-recombinante"),
        )
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for grupo in grupos:
                for slug in grupo:
                    with self.subTest(slug=slug):
                        for pagina in (estatica, self.pg):
                            pagina.goto(self.base + f"fichas/{slug}.html")
                            secao = pagina.locator(".pagina-pep section").filter(
                                has=pagina.get_by_role("heading", name="Fichas relacionadas")
                            )
                            self.assertIn("Diferenças principais", secao.inner_text())
                            for outro in grupo:
                                if outro != slug:
                                    self.assertEqual(1, secao.locator(f'a[href="fichas/{outro}.html"]').count())
                            if slug in ("igf-1-des-1-3", "des-1-3-igf-1"):
                                self.assertIn("nomes da mesma variante", secao.inner_text())
        finally:
            sem_js.close()

    def test_formas_de_ativos_tem_quadro_e_fichas_individuais(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            casos = (
                ("testosterona", "testosterone-cypionate", "testosterone-propionate"),
                ("testosterone-cypionate", "testosterone-enanthate", "testosterone-propionate"),
                ("teriparatida", "acetato-de-teriparatida", None),
                ("acetato-de-teriparatida", "acetato-de-teriparatida", None),
            )
            for slug, primeiro, segundo in casos:
                with self.subTest(slug=slug):
                    for pagina in (estatica, self.pg):
                        resposta = pagina.goto(self.base + f"fichas/{slug}.html")
                        self.assertEqual(200, resposta.status)
                        tabela = pagina.locator(".formas-relacionadas table")
                        self.assertIn("Diferenças entre formas", tabela.inner_text())
                        self.assertEqual(1, tabela.locator(f'a[href="fichas/{primeiro}.html"]').count())
                        if segundo:
                            self.assertEqual(1, tabela.locator(f'a[href="fichas/{segundo}.html"]').count())
                            self.assertIn("Sem dado confiável específico para esta forma", tabela.inner_text())
            self.pg.goto(self.base + "fichas/teriparatida.html")
            ausentes = self.pg.evaluate("""() => PEPTIDES.flatMap(p => (p._formas || [])
                .filter(f => !f.slug || !porSlug(f.slug)).map(f => f.nome))""")
            self.assertEqual([], ausentes)
        finally:
            sem_js.close()

    def test_vrx_0075_descreve_evidencia_pre_clinica_e_fonte_primaria(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            estatica.goto(self.base + "fichas/vrx-0075.html")
            self.pg.goto(self.base + "fichas/vrx-0075.html")
            for pagina in (estatica, self.pg):
                conteudo = pagina.locator(".pagina-pep")
                self.assertIn("VRX-0075", conteudo.inner_text())
                self.assertIn("ratos", conteudo.inner_text())
                self.assertIn("humanos", conteudo.inner_text())
                self.assertGreaterEqual(conteudo.locator('a[href="https://doi.org/10.2337/db26-2839-LB"]').count(), 1)
        finally:
            sem_js.close()

    def test_comparacao_antiga_oferece_opcoes_separadas(self):
        self.pg.goto(self.base + "comparar/anamorelina-vs-ipamorelina-cjc-1295.html")
        conteudo = self.pg.locator(".pagina-pep")
        self.assertIn("substâncias distintas", conteudo.inner_text())
        for slug in ("ipamorelina", "cjc-1295-com-dac", "cjc-1295-sem-dac"):
            self.assertEqual(1, conteudo.locator(f'a[href="comparar.html?a=anamorelina&b={slug}"]').count())

    def test_novas_fichas_de_estudos_tem_fontes_e_nao_prometem_eficacia(self):
        casos = (("ly4086940", "NCT07890376"), ("azd9550", "NCT06151964"),
                 ("pf-08653945", "NCT07575932"))
        for slug, nct in casos:
            with self.subTest(slug=slug):
                self.pg.goto(self.base + f"fichas/{slug}.html")
                conteudo = self.pg.locator(".pagina-pep")
                self.assertIn("Fase 2", conteudo.inner_text())
                self.assertGreaterEqual(
                    conteudo.locator(f'a[href="https://clinicaltrials.gov/study/{nct}"]').count(), 1
                )
                self.assertIn("avaliação", conteudo.inner_text())

    def test_metabolismo_distingue_estudos_animais_de_beneficio_humano(self):
        casos = [
            ("mots-c", "MOTS-c", "camundongos", "não demonstra que administrar MOTS-c"),
            ("slu-pp-332", "SLU-PP-332", "camundongos", "Não há demonstração de emagrecimento"),
            ("5-amino-1mq", "5-amino-1MQ", "camundongos", "não demonstram emagrecimento"),
            ("aicar-acadesina", "AICAR (acadesina)", "camundongos", "não demonstram benefício"),
        ]
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for slug, nome, modelo, limite in casos:
                with self.subTest(nome=nome):
                    estatica.goto(self.base + f"fichas/{slug}.html")
                    resumo_estatico = estatica.locator("#visao-geral").inner_text()
                    self.assertIn(modelo, resumo_estatico)
                    self.assertIn(limite, resumo_estatico)
                    self.pg.goto(self.base + f"peptideo.html?p={slug}")
                    resumo_dinamico = self.pg.locator("#visao-geral").inner_text()
                    self.assertIn(modelo, resumo_dinamico)
                    self.assertIn(limite, resumo_dinamico)
                    self.assertIn("PubMed", self.pg.locator(".pagina-pep").inner_text())
        finally:
            sem_js.close()

    def test_resultados_de_peso_informam_contexto_e_comparador(self):
        casos = [
            ("semaglutida", "14,9%", "2,4%", "sem diabetes"),
            ("tirzepatida", "20,9%", "3,1%", "sem diabetes"),
            ("retatrutida", "24,2%", "2,1%", "fase 2"),
            ("tesamorelina", "15,2%", "5,0%", "gordura visceral"),
            ("liraglutida", "8,0%", "2,6%", "sem diabetes"),
            ("cagrilintida", "20,4%", "3,0%", "combinação"),
            ("survodutida", "14,9%", "2,8%", "fase 2"),
            ("mazdutida", "12,55%", "0,45%", "chineses"),
        ]
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            for slug, resultado, placebo, contexto in casos:
                with self.subTest(slug=slug):
                    estatica.goto(self.base + f"fichas/{slug}.html")
                    resumo = estatica.locator("#visao-geral").inner_text()
                    for trecho in (resultado, placebo, contexto, "placebo"):
                        self.assertIn(trecho, resumo)
                    self.pg.goto(self.base + f"peptideo.html?p={slug}")
                    dinamico = self.pg.locator("#visao-geral").inner_text()
                    for trecho in (resultado, placebo, contexto, "placebo"):
                        self.assertIn(trecho, dinamico)
        finally:
            sem_js.close()

    def test_aod_distingue_estudos_em_roedores_de_eficacia_humana(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            estatica.goto(self.base + "fichas/aod-9604.html")
            self.pg.goto(self.base + "peptideo.html?p=aod-9604")
            for pagina in (estatica, self.pg):
                resumo = pagina.locator("#visao-geral").inner_text()
                self.assertIn("roedores", resumo)
                self.assertIn("não demonstram eficácia", resumo)
        finally:
            sem_js.close()

    def test_mazdutida_situa_aprovacao_e_limita_alcance_geografico(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            estatica.goto(self.base + "fichas/mazdutida.html")
            self.pg.goto(self.base + "peptideo.html?p=mazdutida")
            for pagina in (estatica, self.pg):
                texto = pagina.locator(".pagina-pep").inner_text()
                self.assertIn("China", texto)
                self.assertIn("não significa aprovação em outros países", texto)
                self.assertNotIn("Sem apresentação aprovada", texto)
                self.assertNotIn("Não aprovada nas principais agências", texto)
        finally:
            sem_js.close()

    def test_resultados_estruturados_aparecem_com_contexto_nas_duas_fichas(self):
        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            estatica = sem_js.new_page()
            estatica.goto(self.base + "fichas/semaglutida.html")
            self.pg.goto(self.base + "peptideo.html?p=semaglutida")
            self.pg.locator("#resultados-estudos summary").first.wait_for()
            for pagina in (estatica, self.pg):
                texto = pagina.locator(".pagina-pep").text_content()
                for trecho in ("Resultados estruturados de estudos", "Dados organizados automaticamente",
                               "não uma revisão completa",
                               "Nível deste registro:", "Estudo em humanos",
                               "não avalia a qualidade do estudo nem comprova benefício",
                               "NCT03548935", "In-trial observation period", "On-treatment observation period",
                               "População analisada", "Grupo Placebo"):
                    self.assertIn(trecho, texto)
                self.assertNotIn("sem IA", texto)
                self.assertNotIn("sem revisão profissional", texto)
                self.assertGreaterEqual(pagina.locator('a[href="https://clinicaltrials.gov/study/NCT03548935"]').count(), 1)
        finally:
            sem_js.close()

    def test_estudos_antigos_alertam_identidade_nao_verificada(self):
        estudos = [
            {"nct": "NCT12345678", "titulo": "Anterior", "fase": "", "doses": ["10 mg"],
             "braco": {"nome": "Outro medicamento", "texto": "Dose de outro medicamento"},
             "esquema": {"tags": ["Ciclo antigo"], "trechos": ["Detalhe antigo"]}},
            {"nct": "NCT87654321", "titulo": "Atual", "fase": "", "doses": ["5 mg"],
             "intervencaoVerificada": True},
        ]
        self.ctx.route("**/dados/estudos/index.json", lambda rota: rota.fulfill(json=["semaglutida"]))
        self.ctx.route("**/dados/estudos/semaglutida.json", lambda rota: rota.fulfill(json=estudos))
        self.pg.goto(self.base + "fichas/semaglutida.html")
        registros = self.pg.locator("#estudos-dose .estudo-dose")
        registros.first.wait_for()
        self.assertIn("correspondência da intervenção não foi verificada", registros.nth(0).text_content())
        self.assertIn("podem se referir a outra intervenção", registros.nth(0).text_content())
        self.assertNotIn("10 mg", registros.nth(0).text_content())
        self.assertNotIn("Outro medicamento", registros.nth(0).text_content())
        self.assertNotIn("Ciclo antigo", registros.nth(0).text_content())
        self.assertIn("NCT12345678", registros.nth(0).text_content())
        self.assertIn("5 mg", registros.nth(1).text_content())
        self.assertNotIn("Registro anterior", registros.nth(1).text_content())
        self.assertIn("tratamentos concomitantes", self.pg.locator("#estudos-dose").text_content())

    def test_resultados_indisponiveis_e_falha_sao_distinguidos(self):
        self.pg.goto(self.base + "peptideo.html?p=mots-c")
        self.pg.get_by_text("Nenhum resultado estruturado disponível", exact=False).wait_for()
        self.ctx.route("**/dados/resultados-estudos/index.json", lambda rota: rota.fulfill(status=503, body="erro"))
        self.pg.goto(self.base + "peptideo.html?p=mots-c")
        self.pg.locator("#resultados-estudos").get_by_text("Não foi possível carregar", exact=False).wait_for()

    def test_resultados_escapam_texto_da_fonte(self):
        self.ctx.route("**/dados/resultados-estudos/index.json", lambda rota: rota.fulfill(json=["semaglutida"]))
        self.ctx.route("**/dados/resultados-estudos/semaglutida.json", lambda rota: rota.fulfill(json={
            "consultado_em": "2026-01-01",
            "estudos": [{"nct": "NCT12345678", "titulo": "<img src=x onerror=alert(1)>",
                         "atualizado_em": "2025-01-01", "linhas": ["<script>teste</script>"],
                         "preservado": True, "consultado_em_registro": "2024-01-01"}],
        }))
        self.pg.goto(self.base + "peptideo.html?p=semaglutida")
        caixa = self.pg.locator("#resultados-estudos")
        caixa.locator("summary").wait_for()
        self.assertIn("<img src=x onerror=alert(1)>", caixa.text_content())
        self.assertIn("Registro anterior preservado", caixa.text_content())
        self.assertIn("2024-01-01", caixa.text_content())
        self.assertEqual(0, caixa.locator("img, script").count())

    def test_busca_duracao_por_marca_e_sem_dados(self):
        self.pg.goto(self.base + "duracao.html")
        self.pg.locator("#filtro-dur").fill("ozempic")
        self.assertIn("Semaglutida", self.pg.locator("#tab-dur").inner_text())
        self.assertIn("Ozempic", self.pg.locator("#tab-dur").inner_text())
        self.pg.locator("#filtro-dur").fill("nome inexistente")
        self.assertIn("Consulte a bula", self.pg.locator("#dur-contagem").inner_text())

    def test_alvos_distinguem_substancia_e_nome_comercial(self):
        self.pg.goto(self.base + "alvos.html")
        self.pg.locator("#filtro-alvo").fill("ozempic")
        item = self.pg.locator('.alvo-substancias li:has(a[href="peptideo.html?p=semaglutida"])').first
        self.assertIn("Semaglutida", item.locator(".alvo-substancia").inner_text())
        self.assertIn("Nomes comerciais", item.locator(".alvo-marcas summary").inner_text())
        self.assertIn("Ozempic", item.locator(".alvo-marcas summary").inner_text())
        item.locator("summary").click()
        self.assertIn("Wegovy", item.locator(".alvo-marcas span").inner_text())

    def test_marcas_curadas_nao_sao_herdadas_por_variantes_distintas(self):
        self.pg.goto(self.base + "index.html")
        marcas = self.pg.evaluate("""() => ({
            insulina: marcasDe({nome: "Insulina"}),
            glargina: marcasDe({nome: "Insulina glargina"}),
            lispro: marcasDe({nome: "Insulina lispro"}),
            glp1: marcasDe({nome: "Glucagon-like Peptide 1"}),
            levotiroxina: marcasDe({nome: "Levotiroxina (T4)"})
        })""")
        self.assertIn("Admelog", marcas["insulina"])
        self.assertNotIn("Admelog", marcas["glargina"])
        self.assertNotIn("Lantus", marcas["lispro"])
        self.assertNotIn("GlucaGen", marcas["glp1"])
        self.assertIn("Synthroid", marcas["levotiroxina"])

    def test_vitamina_e_nao_atribui_marcas_ao_retinol(self):
        self.pg.goto(self.base + "fichas/vitamina-a-retinol.html")
        self.assertNotIn("Aquasol E", self.pg.locator(".pagina-pep").text_content())
        self.assertNotIn("Aquasol E", self.pg.evaluate("() => marcasDe(porSlug('vitamina-a-retinol'))"))
        self.pg.goto(self.base + "fichas/vitamin-e.html")
        self.assertIn("Aquasol E", self.pg.locator(".pagina-pep").text_content())
        self.assertEqual("vitamina", self.pg.evaluate("() => chaveTipo(porSlug('vitamin-e'))"))

    def test_protocolo_de_medicamento_sem_meia_vida(self):
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.locator("#novo").click()
        self.pg.locator("#f-nome").fill("diazepam")
        self.pg.locator(".ac-lista:visible li").first.click()
        self.assertIn("Ficha automática", self.pg.locator("#f-dica").inner_text())
        self.assertEqual("", self.pg.locator("#f-meia-vida").input_value())
        self.assertIn("Sem valor confiável", self.pg.locator("#f-meia-vida-ajuda").inner_text())
        self.assertIn("Via sem dados", self.pg.locator("#f-alertas").inner_text())

    def test_pureza_invalida_nao_produz_resultado(self):
        self.pg.goto(self.base + "calculadora.html#raw")
        self.pg.locator("#raw-a-total").fill("30")
        self.pg.locator("#raw-a-po").fill("1")
        self.pg.locator("#raw-b-total").fill("30")
        self.pg.locator("#raw-b-pct").fill("1")
        self.pg.locator("#raw .raw-mais summary").click()
        for valor in ("101", ""):
            self.pg.locator("#raw-a-pur").fill(valor)
            self.assertTrue(self.pg.locator("#raw-pureza-aviso").is_visible())
            self.assertTrue(self.pg.locator("#raw-saida").is_hidden())
            self.assertTrue(self.pg.locator("#raw-b-saida").is_hidden())
        self.pg.locator("#raw-a-pur").fill("50")
        self.assertFalse(self.pg.locator("#raw-saida").is_hidden())
        self.assertFalse(self.pg.locator("#raw-b-saida").is_hidden())

    def test_calculadora_nao_inventa_via_da_ficha(self):
        self.pg.goto(self.base + "calculadora.html?p=diazepam")
        self.assertIn("Confirme a apresentação, a via e a dose", self.pg.locator("#calc-ctx").inner_text())
        self.assertIn("Escolha a dose", self.pg.locator("#destaque").inner_text())

    def test_calculadora_abre_no_topo_sem_ocultar_cabecalho(self):
        for largura in (390, 1280):
            with self.subTest(largura=largura):
                self.pg.set_viewport_size({"width": largura, "height": 800})
                self.pg.goto(self.base + "index.html")
                self.pg.locator('header a[href="calculadora.html"]:visible').first.click()
                self.pg.wait_for_url("**/calculadora.html")
                self.pg.wait_for_timeout(300)
                self.assertEqual(0, self.pg.evaluate("window.scrollY"))
                self.assertGreaterEqual(
                    self.pg.locator("header").evaluate("el => el.getBoundingClientRect().top"), 0
                )
                self.pg.locator("#tab-conv").click()
                self.assertTrue(self.pg.locator("#conv").is_visible())
                self.pg.locator("#tab-reconst").click()
                self.assertTrue(self.pg.locator("#aba-reconst").is_visible())

    def test_bula_preserva_contexto_de_humanos_e_animais(self):
        trecho = "Em roedores houve tumores. Não se sabe se isso ocorre em humanos. • Contraindicado em pacientes com histórico familiar."
        self.ctx.route("**/dados/bulas/index.json", lambda rota: rota.fulfill(json=["semaglutida"]))
        self.ctx.route("**/dados/bulas/semaglutida.json", lambda rota: rota.fulfill(json={
            "fonte": "DailyMed",
            "coletadaEm": "2026-01-15T12:00:00+00:00",
            "bulas": [{"via": "Oral", "setid": "teste", "titulo": "Teste",
                       "secoes": {"caixa": {"pt": trecho}}}],
        }))
        self.pg.goto(self.base + "fichas/semaglutida.html")
        bula = self.pg.locator("#bula-oficial")
        bula.locator(".bula-trecho").first.wait_for()
        self.assertEqual(trecho, bula.locator(".bula-trecho").first.inner_text())
        self.assertNotIn("Em humanos", bula.inner_text())
        self.assertIn("coleta registrada em", bula.inner_text())
        self.assertIn("2026", bula.inner_text())

    def test_bula_da_forma_exige_identificador_e_sinaliza_historico(self):
        codigo = "CHEMBL1201101"
        dados = {
            "formaId": codigo, "ingrediente": "TESTOSTERONE CYPIONATE",
            "fonte": "DailyMed", "coletadaEm": "2026-01-15T12:00:00+00:00",
            "ultimaTentativa": {"status": "nao_identificada", "data": "2026-02-01"},
            "bulas": [{"via": "Intramuscular", "setid": "teste", "titulo": "Produto teste",
                       "secoes": {"indicacoes": {"en": "Original indication for this product."},
                                  "advertencias": {"en": "Original warnings for this product."}}}],
        }
        estado = {"dados": dados, "indice": [codigo], "falha": False}
        self.ctx.route("**/dados/bulas/formas/index.json",
                       lambda rota: rota.fulfill(json=estado["indice"]))
        def responder(rota):
            if estado["falha"]:
                rota.abort()
            else:
                rota.fulfill(json=estado["dados"])
        self.ctx.route(f"**/dados/bulas/formas/{codigo}.json", responder)
        bula = self.pg.locator("#bula-oficial")
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        bula.locator(".bula-trecho").first.wait_for(state="attached")
        self.assertIn("Indicações", bula.inner_text())
        self.assertIn("Advertências", bula.inner_text())
        self.assertIn("coleta anterior", bula.inner_text())
        self.assertIn("não comprova situação regulatória atual", bula.inner_text())
        self.assertIn("Original indication", bula.text_content())
        for identificador in (None, "CHEMBL999"):
            with self.subTest(identificador=identificador):
                estado["dados"] = {**dados, "formaId": identificador}
                self.pg.reload()
                bula.locator(".fonte-status").wait_for()
                self.assertIn("Nenhum registro disponível", bula.inner_text())
                self.assertNotIn("Original indication", bula.text_content())
        estado["indice"] = []
        self.pg.reload()
        bula.locator(".fonte-status").wait_for()
        self.assertIn("Nenhum registro disponível", bula.inner_text())
        estado["indice"] = [codigo]
        estado["falha"] = True
        self.pg.reload()
        bula.locator(".fonte-status").wait_for()
        self.assertIn("Não foi possível carregar", bula.inner_text())

    def test_redirecionamento_de_ficha_nao_cancela_carregamentos(self):
        falhas = []
        self.pg.on("requestfailed", lambda req: falhas.append(req.url) if req.url.startswith(self.base) else None)
        self.pg.goto(self.base + "peptideo.html?p=diazepam")
        self.pg.wait_for_url("**/fichas/diazepam.html")
        self.pg.locator("#conteudo .conteudo-ficha").wait_for(state="visible")
        self.pg.wait_for_timeout(500)
        self.assertEqual([], falhas)

    def test_paginas_de_ferramentas_nao_baixam_fila_de_revisao(self):
        for pagina in ("alvos.html", "calculadora.html", "corpo.html",
                       "duracao.html", "interacoes.html", "meus-protocolos.html",
                       "buscar.html", "estatisticas.html", "favoritos.html",
                       "privacidade.html", "sobre.html"):
            with self.subTest(pagina=pagina):
                self.pg.goto(self.base + pagina)
                self.assertEqual(0, self.pg.locator('script[src$="revisao-pendente.js"]').count())
        self.pg.goto(self.base + "index.html")
        self.assertEqual(1, self.pg.locator('script[src$="revisao-pendente.js"]').count())

    def test_interacoes_funciona_com_teclado_e_leitor_de_tela(self):
        self.pg.goto(self.base + "interacoes.html")
        self.assertIn("Não é um verificador completo de interações medicamentosas", self.pg.locator("main .aviso-det").inner_text())
        for rotulo, nome in (("Primeira substância", "Semaglutida"), ("Segunda substância", "Tirzepatida")):
            campo = self.pg.get_by_role("combobox", name=rotulo)
            campo.fill(nome[:5])
            campo.press("ArrowDown")
            self.assertEqual("true", campo.get_attribute("aria-expanded"))
            opcao_id = campo.get_attribute("aria-activedescendant")
            opcao = self.pg.locator(f"#{opcao_id}")
            self.assertIn(nome, opcao.inner_text())
            self.assertEqual("true", opcao.get_attribute("aria-selected"))
            self.assertEqual(campo.get_attribute("aria-controls"), opcao.locator("..").get_attribute("id"))
            campo.press("Enter")
            self.assertEqual(nome, campo.input_value())
            self.assertIsNone(campo.get_attribute("aria-activedescendant"))
        self.assertIn("Semaglutida + Tirzepatida", self.pg.locator("#vres").inner_text())
        self.assertIn("ausência de alerta não significa", self.pg.locator("#vres").inner_text())
        self.assertIn("Não verifica todas as interações", self.pg.locator("#vres").inner_text())
        campo.fill("substância inexistente xyz")
        campo.press("ArrowDown")
        self.assertIsNone(campo.get_attribute("aria-activedescendant"))

    def test_busca_por_marca_abre_ficha(self):
        self.pg.goto(self.base + "index.html")
        self.pg.locator("#busca").fill("Ozempic")
        link = self.pg.locator("#lista #semaglutida h3 a")
        link.wait_for(state="visible")
        link.click()
        self.pg.locator("#conteudo .conteudo-ficha").wait_for(state="visible")
        self.assertIn("Semaglutida", self.pg.locator("#conteudo").inner_text())

    def test_busca_destaca_marca_e_grafia_aproximada(self):
        self.pg.goto(self.base + "index.html")
        campo = self.pg.locator("#busca")
        campo.fill("Ozempic")
        self.assertIn("nome comercial pesquisado: ozempic", self.pg.locator("#lista #semaglutida").inner_text().lower())
        self.assertIn("marca: ozempic", self.pg.locator("#sug-catalogo").inner_text().lower())
        campo.fill("ozempik")
        self.assertIn("possível nome comercial: ozempic", self.pg.locator("#lista #semaglutida").inner_text().lower())
        self.assertIn("grafia semelhante", self.pg.locator("#lista #semaglutida").inner_text())
        campo.fill("semaglutda")
        self.assertIn("grafia semelhante", self.pg.locator("#lista #semaglutida").inner_text())
        self.pg.goto(self.base + "buscar.html?q=Ozempic")
        item = self.pg.locator("#resultados li").filter(has=self.pg.get_by_role("link", name="Semaglutida", exact=True)).first
        self.assertIn("nome comercial pesquisado: ozempic", item.inner_text().lower())

    def test_busca_agrupa_formas_relacionadas_e_mostra_suas_diferencas(self):
        self.pg.goto(self.base + "buscar.html?q=testosterona")
        resultado = self.pg.locator("#resultados > section.boas:first-of-type .res-busca > li").filter(
            has=self.pg.get_by_role("link", name="Testosterona", exact=True)
        )
        self.assertEqual(1, resultado.count())
        resultado.locator(".formas-busca > summary").click()
        texto = resultado.inner_text().lower()
        self.assertIn("cipionato de testosterona", texto)
        self.assertIn("enantato de testosterona", texto)
        self.assertIn("undecanoato de testosterona", texto)
        self.assertIn("vias:", texto)
        self.assertIn("marcas:", texto)
        self.assertIn("8 dias", texto)
        self.assertIn("2 a 4 semanas", texto)
        self.assertIn("10 semanas", texto)
        self.assertIn("autorização", texto)
        status = self.pg.evaluate("""() => {
            const principal = porSlug('testosterona');
            const formaCipionato = principal._formas.find(f => f.original === 'Testosterone Cypionate');
            const formaPropionato = principal._formas.find(f => f.original === 'Testosterone Propionate');
            const anteriorCipionato = APROVACOES_FORMAS.formas[formaCipionato.id];
            const anteriorPropionato = APROVACOES_FORMAS.formas[formaPropionato.id];
            delete APROVACOES_FORMAS.formas[formaCipionato.id];
            delete APROVACOES_FORMAS.formas[formaPropionato.id];
            const estadoPai = fontesRegulatorias(principal).find(f => f.orgao === 'FDA (EUA)').situacao;
            const estadoCipionato = fontesRegulatorias(formaCipionato).find(f => f.orgao === 'FDA (EUA)').situacao;
            const resumoCipionato = htmlRegulatorioForma(formaCipionato);
            const estadoForma = fontesRegulatorias(formaPropionato).find(f => f.orgao === 'FDA (EUA)').situacao;
            const anterior = APROVACOES_AUTO['testosterone-propionate'];
            APROVACOES_AUTO['testosterone-propionate'] = {
                fda: {desde: '2026-01-01', marcas: ['Produto de teste']},
                fdaVerificadoEm: '2026-01-02'
            };
            const estadoLegado = fontesRegulatorias(formaPropionato).find(f => f.orgao === 'FDA (EUA)').situacao;
            APROVACOES_FORMAS.formas[formaPropionato.id] = {
                fda: {situacao: 'autorizado', verificadoEm: '2026-01-02', registros: ['Produto de teste']}
            };
            const estadoFormaVerificada = fontesRegulatorias(formaPropionato).find(f => f.orgao === 'FDA (EUA)').situacao;
            if (anterior) APROVACOES_AUTO['testosterone-propionate'] = anterior;
            else delete APROVACOES_AUTO['testosterone-propionate'];
            if (anteriorCipionato) APROVACOES_FORMAS.formas[formaCipionato.id] = anteriorCipionato;
            if (anteriorPropionato) APROVACOES_FORMAS.formas[formaPropionato.id] = anteriorPropionato;
            else delete APROVACOES_FORMAS.formas[formaPropionato.id];
            return {estadoPai, estadoCipionato, resumoCipionato, estadoForma, estadoLegado, estadoFormaVerificada};
        }""")
        self.assertEqual("autorizado", status["estadoPai"])
        self.assertEqual("nao_verificado", status["estadoCipionato"])
        self.assertIn("Ativo-base: autorização localizada em FDA (EUA)", status["resumoCipionato"])
        self.assertIn("autorização desta forma não confirmada", status["resumoCipionato"])
        self.assertEqual("nao_verificado", status["estadoForma"])
        self.assertEqual("nao_verificado", status["estadoLegado"])
        self.assertEqual("autorizado", status["estadoFormaVerificada"])

        self.pg.goto(self.base + "buscar.html?q=estradiol")
        resultado_estradiol = self.pg.locator("#resultados > section.boas:first-of-type .res-busca > li").filter(
            has=self.pg.get_by_role("link", name="Estradiol", exact=True)
        )
        self.assertEqual(1, resultado_estradiol.count())
        resultado_estradiol.locator(".formas-busca > summary").click()
        self.assertIn("cipionato de estradiol", resultado_estradiol.inner_text().lower())

        self.pg.goto(self.base + "buscar.html?q=nandrolona")
        resultado_nandrolona = self.pg.locator("#resultados > section.boas:first-of-type .res-busca > li").filter(
            has=self.pg.get_by_role("link", name="Nandrolona", exact=True)
        )
        self.assertEqual(1, resultado_nandrolona.count())
        resultado_nandrolona.locator(".formas-busca > summary").click()
        texto_nandrolona = resultado_nandrolona.inner_text().lower()
        self.assertIn("fenpropionato de nandrolona", texto_nandrolona)
        self.assertIn("sem dado confiável específico para esta forma", texto_nandrolona)
        self.assertIn("autorização", texto_nandrolona)

        self.pg.goto(self.base + "buscar.html?q=abiraterona")
        resultado_abiraterona = self.pg.locator("#resultados > section.boas:first-of-type .res-busca > li").filter(
            has=self.pg.get_by_role("link", name="Abiraterona", exact=True)
        )
        self.assertEqual(1, resultado_abiraterona.count())
        resultado_abiraterona.locator(".formas-busca > summary").click()
        texto_abiraterona = resultado_abiraterona.inner_text()
        self.assertIn("acetato de abiraterona", texto_abiraterona.lower())
        self.assertIn("Sobre esta forma:", texto_abiraterona)
        self.assertIn("agrupada com Abiraterona", texto_abiraterona)

        self.pg.goto(self.base + "fichas/testosterona.html")
        ficha_testosterona = self.pg.locator("#formas-relacionadas").inner_text()
        self.assertIn("Cipionato de Testosterona", ficha_testosterona)
        self.assertIn("Meia-vida aproximada de 8 dias", ficha_testosterona)
        self.assertIn("autorização desta forma não confirmada", ficha_testosterona.lower())
        self.assertIn("ativo-base: autorização localizada em fda (eua)", ficha_testosterona.lower())
        for nome, slug_forma in (
            ("Cipionato de Testosterona", "testosterone-cypionate"),
            ("Enantato de Testosterona", "testosterone-enanthate"),
            ("Propionato de Testosterona", "testosterone-propionate"),
            ("Undecanoato de Testosterona", "testosterone-undecanoate"),
        ):
            link_forma = self.pg.locator("#formas-relacionadas li").filter(
                has_text=nome
            ).get_by_role("link", name=nome, exact=True)
            self.assertTrue(link_forma.get_attribute("href").endswith(f"fichas/{slug_forma}.html"))
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        self.assertIn("Cipionato de Testosterona", self.pg.locator(".titulo-pep").inner_text())
        self.assertIn("Ver todas as formas", self.pg.locator(".formas-relacionadas").inner_text())
        ficha_cipionato = self.pg.locator(".formas-relacionadas").inner_text()
        self.assertIn("Éster da testosterona em solução oleosa intramuscular", ficha_cipionato)
        self.assertIn("Meia-vida aproximada de 8 dias", ficha_cipionato)
        self.assertIn("autorização", ficha_cipionato.lower())
        self.pg.goto(self.base + "fichas/testosterone-enanthate.html")
        ficha_enantato = self.pg.locator(".formas-relacionadas").inner_text()
        self.assertIn("Éster da testosterona em depósito oleoso intramuscular", ficha_enantato)
        self.assertIn("absorção lenta", ficha_enantato)
        self.assertIn("não informa meia-vida específica para o éster", ficha_enantato)
        self.pg.goto(self.base + "fichas/testosterone-propionate.html")
        ficha_propionato = self.pg.locator(".formas-relacionadas").inner_text()
        self.assertIn("não se pode inferir duração, meia-vida ou equivalência", ficha_propionato)
        self.assertIn("Sem dado confiável específico para esta forma", ficha_propionato)
        self.assertIn("autorização", ficha_propionato.lower())
        self.pg.goto(self.base + "fichas/testosterone-undecanoate.html")
        self.assertIn("Undecanoato de Testosterona", self.pg.locator(".titulo-pep").inner_text())
        ficha_undecanoato = self.pg.locator(".formas-relacionadas").inner_text()
        self.assertIn("formulações orais e intramusculares", ficha_undecanoato)
        self.assertIn("10 semanas", ficha_undecanoato)

    def test_ficha_separa_visao_geral_e_detalhes_tecnicos(self):
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        resumo = self.pg.locator("#visao-geral")
        self.assertIn("Éster da testosterona", resumo.inner_text())
        self.assertIn("O que se sabe", resumo.inner_text())
        self.assertIn("autorização", resumo.inner_text().lower())
        self.assertIn("riscos não foram organizados", resumo.inner_text())
        self.assertNotIn("Fase no catálogo: Aprovado", resumo.inner_text())
        self.assertEqual(0, self.pg.locator(".pagina-pep > p").first.get_by_text("Aprovado", exact=True).count())
        regulatorio = self.pg.locator("#cap-6").locator("xpath=following-sibling::section[1]")
        self.assertIn("O ChEMBL registra 1978 como ano da primeira aprovação", regulatorio.inner_text())
        self.assertIn("não informa, por si só, a autorização atual", regulatorio.inner_text())
        self.assertEqual(4, regulatorio.locator(".locais-lista > li").count())
        contexto = self.pg.locator(".contexto-ativo")
        self.assertIn("não uma avaliação específica de Cipionato de Testosterona", contexto.inner_text())
        self.assertIn("hipogonadismo confirmado", contexto.inner_text())
        self.assertIn("fertilidade", contexto.inner_text())
        self.assertTrue(contexto.get_by_role("link", name="Ver ficha e fontes de Testosterona").get_attribute("href").endswith("fichas/testosterona.html"))

        tecnico = self.pg.locator("section.tecnico").filter(has=self.pg.get_by_role("button", name="Mecanismo de ação"))
        botao = tecnico.get_by_role("button", name="Mecanismo de ação")
        self.assertEqual("false", botao.get_attribute("aria-expanded"))
        botao.focus()
        self.pg.keyboard.press("Enter")
        self.assertEqual("true", botao.get_attribute("aria-expanded"))
        self.assertTrue(tecnico.locator("p").first.is_visible())

        self.pg.goto(self.base + "fichas/testosterona.html")
        self.assertIn("O que se sabe", self.pg.locator("#visao-geral").inner_text())
        self.assertIn("Fase no catálogo:", self.pg.locator("#visao-geral").inner_text())
        self.assertTrue(self.pg.locator("#bloco-riscos").is_visible())
        riscos = self.pg.evaluate("() => porSlug('testosterona').riscos")
        self.assertIn(riscos, self.pg.locator("#visao-geral").inner_text())

        sem_js = self.navegador.new_context(java_script_enabled=False)
        try:
            pagina = sem_js.new_page()
            pagina.goto(self.base + "fichas/testosterone-cypionate.html")
            self.assertIn("Éster da testosterona", pagina.locator("#visao-geral").inner_text())
            self.assertIn("autorização", pagina.locator("#visao-geral").inner_text().lower())
            self.assertIn("não uma avaliação específica", pagina.locator(".contexto-ativo").inner_text())
            self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
            estatico = pagina.locator("#visao-geral .forma-regulatoria > ul").first.all_text_contents()
            dinamico = self.pg.locator("#visao-geral .forma-regulatoria > ul").first.all_text_contents()
            self.assertEqual(estatico, dinamico)
        finally:
            sem_js.close()

    def test_somente_fichas_com_formas_carregam_dados_regulatorios_das_formas(self):
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.assertEqual(0, self.pg.locator('script[src="dados/aprovacoes-formas.js"]').count())
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        self.assertEqual(1, self.pg.locator('script[src="dados/aprovacoes-formas.js"]').count())

    def test_situacao_regulatoria_distingue_pendente_parcial_e_retirado(self):
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        resumos = self.pg.evaluate("""() => {
            const f = {nome: 'Forma teste', original: 'Forma teste'};
            const chave = 'forma-teste';
            const anterior = APROVACOES_AUTO[chave];
            try {
                APROVACOES_AUTO[chave] = {};
                const pendente = htmlLocais(f, true);
                APROVACOES_AUTO[chave] = {anvisa: {situacao: 'consulta_parcial'}};
                const parcial = htmlLocais(f, true);
                APROVACOES_AUTO[chave] = {ema: {situacao: 'retirado'}};
                const retirado = htmlLocais(f, true);
                return {pendente, parcial, retirado};
            } finally {
                if (anterior === undefined) delete APROVACOES_AUTO[chave];
                else APROVACOES_AUTO[chave] = anterior;
            }
        }""")
        self.assertIn("Situação ainda não verificada nas fontes listadas", resumos["pendente"])
        self.assertNotIn("Consulta parcial; não conclusiva", resumos["pendente"])
        self.assertIn("Consulta parcial; não conclusiva", resumos["parcial"])
        self.assertIn('reg-status-retirado', resumos["retirado"])
        self.assertNotIn("Consulta parcial; não conclusiva", resumos["retirado"])

    def test_resultado_especifico_e_falha_nao_herdam_ativo(self):
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        resumos = self.pg.evaluate("""() => {
            const forma = {id: 'CHEMBLTESTE', grupoAtivo: 'testosterona', nome: 'Forma teste'};
            const indice = APROVACOES_FORMAS.detalhes.push('Ingrediente exato') - 1;
            APROVACOES_FORMAS.formas[forma.id] = {
                fda: {situacao: 'falha', tentadoEm: '2026-02-01',
                    ultimo: {situacao: 'autorizado', verificadoEm: '2026-01-01'}},
                ema: {situacao: 'consulta_parcial', verificadoEm: '2026-02-01',
                    ultimo: {situacao: 'autorizado', verificadoEm: '2026-01-01'}},
                anvisa: {situacao: 'autorizado', verificadoEm: '2026-02-01',
                    detalheIndice: indice, registros: ['Produto teste · registro 123']}
            };
            try {
                return {
                    forma: fontesRegulatorias(forma),
                    ficha: fontesRegulatorias({nome: forma.nome, _forma: forma}),
                    html: htmlRegulatorioForma(forma),
                    locais: htmlLocais({nome: forma.nome, _forma: forma}, true)
                };
            } finally { delete APROVACOES_FORMAS.formas[forma.id]; APROVACOES_FORMAS.detalhes.pop(); }
        }""")
        self.assertEqual("falha", resumos["forma"][0]["situacao"])
        self.assertEqual("falha", resumos["ficha"][0]["situacao"])
        self.assertEqual("consulta_parcial", resumos["ficha"][1]["situacao"])
        self.assertEqual("autorizado", resumos["ficha"][2]["situacao"])
        self.assertIn("Último resultado anterior", resumos["html"])
        self.assertIn("não confirma a situação atual", resumos["locais"])
        self.assertIn("Produto teste", resumos["locais"])
        self.assertIn("Ingrediente exato", resumos["locais"])
        self.assertIn("consulta(s) com falha", resumos["html"])

    def test_falha_no_arquivo_regulatorio_e_informada(self):
        self.ctx.route("**/dados/aprovacoes-formas.js", lambda rota: rota.fulfill(status=503, body="erro"))
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        self.assertIn("Não foi possível carregar os dados regulatórios desta forma", self.pg.locator("#visao-geral").inner_text())
        self.assertIn("Não foi possível carregar os dados regulatórios das formas", self.pg.locator("#status-regulatorio").inner_text())

    def test_links_e_controles_da_visao_geral(self):
        self.pg.goto(self.base + "fichas/testosterone-cypionate.html")
        resumo = self.pg.locator("#visao-geral")
        regulatorios = resumo.locator("details.forma-regulatoria")
        regulatorios.locator("summary").click()
        self.assertIn("Esta forma:", regulatorios.inner_text())
        self.assertIn("Princípio ativo (Testosterona), como contexto", regulatorios.inner_text())

        resumo.get_by_role("link", name="Ver todos os riscos").click()
        self.pg.wait_for_url("**/fichas/testosterone-cypionate.html#bloco-riscos")
        self.assertTrue(self.pg.locator("#bloco-riscos").is_visible())
        resumo.get_by_role("link", name="Detalhes técnicos").click()
        self.pg.wait_for_url("**/fichas/testosterone-cypionate.html#cap-2")
        self.assertTrue(self.pg.locator("#cap-2").is_visible())
        self.pg.locator(".contexto-ativo").get_by_role("link", name="Ver ficha e fontes de Testosterona").click()
        self.pg.wait_for_url("**/fichas/testosterona.html")
        self.assertIn("Testosterona", self.pg.locator(".titulo-pep").inner_text())

        self.pg.goto(self.base + "peptideo.html?p=2-mercaptoethanesulfonic-acid")
        self.pg.locator("#visao-geral").get_by_role("link", name="Detalhes técnicos").click()
        self.pg.wait_for_url("**/peptideo.html?p=2-mercaptoethanesulfonic-acid#cap-2")
        self.assertTrue(self.pg.locator("#cap-2").is_visible())

    def test_geracao_estatica_inclui_duracao_e_situacao_regulatoria_da_forma(self):
        forma = {
            "id": "CHEMBL123",
            "nome": "Forma de teste",
            "grupoNome": "Ativo de teste",
            "regulatorio": [
                {"orgao": "FDA (EUA)", "situacao": "autorizado", "url": "https://example.test/fda"},
                {"orgao": "EMA (União Europeia)", "situacao": "nao_verificado", "url": "https://example.test/ema"},
            ],
            "regulatorioAtivo": [
                {"orgao": "Anvisa (Brasil)", "situacao": "autorizado", "url": "https://example.test/anvisa"},
            ],
            "farmacocinetica": {
                "texto": "Nota farmacocinética específica de teste.",
                "fonte": "Bula oficial de teste",
                "url": "https://example.test/label",
            },
        }
        html_forma = html_formas_relacionadas({"nome": "Ativo de teste", "_formas": [forma]}, {"ativo-de-teste"})
        self.assertIn("Nota farmacocinética específica de teste", html_forma)
        self.assertIn("Autorização localizada para produto com esta forma: FDA (EUA)", html_forma)
        self.assertIn("Ainda não verificado", html_forma)
        self.assertIn("não comprova autorização desta apresentação", html_forma)
        self.assertIn("Princípio ativo (Ativo de teste), como contexto", html_forma)

    def test_conversor_usa_potencia_informada(self):
        self.pg.goto(self.base + "calculadora.html#conv")
        self.pg.locator("#conv-pot").fill("20")
        self.pg.locator("#conv-val").fill("100")
        self.assertEqual("5 mg", self.pg.locator("#conv-big").inner_text())
        self.pg.locator("#conv-d-mg").click()
        self.pg.locator("#conv-val").fill("2.5")
        self.assertEqual("50 UI", self.pg.locator("#conv-big").inner_text())
        self.pg.locator("#conv-pot").fill("0")
        self.assertTrue(self.pg.locator("#conv-saida").is_hidden())

    def test_backup_e_restauracao_com_dados_ficticios(self):
        dados = {
            "itens": [{"id": "teste-protocolo", "nome": "Exemplo fictício", "dose": 1, "unid": "mg"}],
            "medidas": [{"id": "teste-medida", "indicador": "peso", "valor": 70, "unidade": "kg", "data": "2026-01-02"}],
        }
        self.pg.evaluate("""dados => {
            localStorage.setItem('meus_protocolos_v1', JSON.stringify(dados.itens));
            localStorage.setItem('meus_protocolos_evolucao_v1', JSON.stringify(dados.medidas));
        }""", dados)
        self.pg.goto(self.base + "meus-protocolos.html")
        with self.pg.expect_download() as download:
            self.pg.locator("#exportar").click()
        copia = json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
        self.assertEqual("teste-protocolo", copia["itens"][0]["id"])
        self.assertEqual("teste-medida", copia["medidas"][0]["id"])
        self.pg.evaluate("""() => {
            localStorage.removeItem('meus_protocolos_v1');
            localStorage.removeItem('meus_protocolos_evolucao_v1');
        }""")
        self.pg.reload()
        arquivo = self.pg.locator("#importar")
        self.assertEqual(0, arquivo.evaluate("(el) => el.tabIndex"))
        arquivo.focus()
        self.assertTrue(arquivo.evaluate("(el) => document.activeElement === el"))
        arquivo.set_input_files({"name": "backup.json", "mimeType": "application/json",
                                 "buffer": json.dumps(copia).encode("utf-8")})
        self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('1 protocolo(s) importado(s)')")
        restaurado = self.pg.evaluate("""() => ({
            itens: JSON.parse(localStorage.getItem('meus_protocolos_v1')),
            medidas: JSON.parse(localStorage.getItem('meus_protocolos_evolucao_v1'))
        })""")
        self.assertEqual("teste-protocolo", restaurado["itens"][0]["id"])
        self.assertEqual("teste-medida", restaurado["medidas"][0]["id"])

    def test_backup_protegido_restaura_com_senha_e_rejeita_senha_errada(self):
        self.pg.evaluate("""() => {
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{id:'teste', nome:'Exemplo privado'}]));
            localStorage.setItem('meus_protocolos_evolucao_v1', JSON.stringify([{id:'medida', indicador:'peso', valor:70, unidade:'kg', data:'2026-01-02'}]));
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.locator("#exportar-protegida").click()
        self.pg.locator("#senha-backup").fill("curta")
        self.pg.locator("#senha-backup-confirmacao").fill("curta")
        self.pg.locator("#form-senha-backup button[type=submit]").click()
        self.assertIn("8 caracteres", self.pg.locator("#senha-backup-erro").inner_text())
        self.pg.locator("#senha-backup").fill("senha de teste segura")
        self.pg.locator("#senha-backup-confirmacao").fill("senha de teste segura")
        with self.pg.expect_download() as download:
            self.pg.locator("#form-senha-backup button[type=submit]").click()
        conteudo = pathlib.Path(download.value.path()).read_text(encoding="utf-8")
        self.assertNotIn("Exemplo privado", conteudo)
        copia = json.loads(conteudo)
        self.assertEqual("guiapeptideos-backup-criptografado", copia["formato"])
        self.pg.evaluate("""() => {
            localStorage.removeItem('meus_protocolos_v1');
            localStorage.removeItem('meus_protocolos_evolucao_v1');
        }""")
        self.pg.reload()
        arquivo = {"name": "backup.json", "mimeType": "application/json", "buffer": conteudo.encode("utf-8")}
        for senha in ("errada", "senha de teste segura"):
            self.pg.locator("#importar").set_input_files(arquivo)
            self.pg.locator("#senha-backup").fill(senha)
            self.pg.locator("#form-senha-backup button[type=submit]").click()
            if senha == "errada":
                self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('Não foi possível abrir')")
                self.assertIsNone(self.pg.evaluate("localStorage.getItem('meus_protocolos_v1')"))
            else:
                self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('1 protocolo(s) importado(s)')")
        self.assertEqual("Exemplo privado", self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))[0].nome"))
        self.assertEqual(70, self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_evolucao_v1'))[0].valor"))
        copia["dados"] = ("A" if copia["dados"][0] != "A" else "B") + copia["dados"][1:]
        self.pg.locator("#importar").set_input_files({
            "name": "backup.json", "mimeType": "application/json", "buffer": json.dumps(copia).encode("utf-8"),
        })
        self.pg.locator("#senha-backup").fill("senha de teste segura")
        self.pg.locator("#form-senha-backup button[type=submit]").click()
        self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('Não foi possível abrir')")
        self.assertEqual("Exemplo privado", self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))[0].nome"))

    def test_copia_bruta_preserva_dados_corrompidos_sem_alterar_armazenamento(self):
        self.pg.on("dialog", lambda dialogo: dialogo.dismiss())
        self.pg.evaluate("""() => {
            localStorage.setItem('meus_protocolos_v1', '{invalido');
            localStorage.setItem('meus_protocolos_evolucao_v1', '[dados-incompletos');
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.locator("#exportar-bruto").locator("..").locator("summary").click()
        with self.pg.expect_download() as download:
            self.pg.locator("#exportar-bruto").click()
        copia = json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
        self.assertEqual("guiapeptideos-resgate-bruto", copia["formato"])
        self.assertEqual("{invalido", copia["protocolos"])
        self.assertEqual("[dados-incompletos", copia["medidas"])
        self.assertEqual("{invalido", self.pg.evaluate("localStorage.getItem('meus_protocolos_v1')"))
        self.assertIn("sem criptografia", self.pg.locator("#msg-imp").inner_text())

    def test_importacao_rejeita_medida_invalida_e_preserva_registros(self):
        atuais = [{"id": "existente", "nome": "Exemplo fictício"}]
        self.pg.evaluate("(dados) => localStorage.setItem('meus_protocolos_v1', JSON.stringify(dados))", atuais)
        self.pg.goto(self.base + "meus-protocolos.html")
        for copia in (
            {"versao": 2, "itens": [{"id": "novo", "nome": "Outro"}], "medidas": [{"id": "m", "valor": 5}]},
            {"versao": 2, "itens": [], "medidas": [{"id": "m", "indicador": "peso", "valor": None, "unidade": "kg", "data": "2026-01-02"}]},
            {"versao": 99, "itens": [{"id": "novo", "nome": "Outro"}], "medidas": []},
        ):
            self.pg.locator("#importar").set_input_files({
                "name": "backup.json", "mimeType": "application/json",
                "buffer": json.dumps(copia).encode("utf-8"),
            })
            self.pg.wait_for_function("document.querySelector('#importar').value === ''")
            self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('Arquivo inválido')")
            self.assertEqual(atuais, self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))"))
        self.pg.locator("#importar").set_input_files({
            "name": "backup.json", "mimeType": "application/json", "buffer": b"{invalido",
        })
        self.pg.wait_for_function("document.querySelector('#importar').value === ''")
        self.assertIn("Arquivo inválido", self.pg.locator("#msg-imp").inner_text())
        self.assertEqual(atuais, self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))"))

    def test_importacao_nao_substitui_registros_com_mesmo_id(self):
        atuais = [{"id": "existente", "nome": "Original"}]
        self.pg.evaluate("(dados) => localStorage.setItem('meus_protocolos_v1', JSON.stringify(dados))", atuais)
        self.pg.goto(self.base + "meus-protocolos.html")
        copia = {"versao": 2, "itens": [{"id": "existente", "nome": "Alterado"}, {"id": "novo", "nome": "Novo"}], "medidas": []}
        self.pg.locator("#importar").set_input_files({
            "name": "backup.json", "mimeType": "application/json",
            "buffer": json.dumps(copia).encode("utf-8"),
        })
        self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('1 protocolo(s) importado(s)')")
        self.assertIn("identificador repetido não substituído", self.pg.locator("#msg-imp").inner_text())
        dados = self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))")
        self.assertEqual(["Original", "Novo"], [x["nome"] for x in dados])

    def test_dados_locais_corrompidos_nao_sao_sobrescritos_ou_exportados_vazios(self):
        self.pg.on("dialog", lambda dialogo: dialogo.dismiss())
        self.pg.evaluate("localStorage.setItem('meus_protocolos_v1', '{invalido')")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.locator("#exportar").click()
        self.assertIn("Não foi possível gerar", self.pg.locator("#msg-imp").inner_text())
        self.pg.locator("#importar").set_input_files({
            "name": "backup.json", "mimeType": "application/json",
            "buffer": json.dumps({"versao": 2, "itens": [{"nome": "Novo"}], "medidas": []}).encode("utf-8"),
        })
        self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('Importação cancelada')")
        self.assertEqual("{invalido", self.pg.evaluate("localStorage.getItem('meus_protocolos_v1')"))

    def test_medicoes_corrompidas_bloqueiam_backup_e_importacao(self):
        self.pg.on("dialog", lambda dialogo: dialogo.dismiss())
        self.pg.evaluate("""() => {
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{id:'original', nome:'Original'}]));
            localStorage.setItem('meus_protocolos_evolucao_v1', '{invalido');
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.locator("#exportar").click()
        self.assertIn("Não foi possível gerar", self.pg.locator("#msg-imp").inner_text())
        self.pg.locator("#importar").set_input_files({
            "name": "backup.json", "mimeType": "application/json",
            "buffer": json.dumps({"versao": 2, "itens": [{"nome": "Novo"}], "medidas": []}).encode("utf-8"),
        })
        self.pg.wait_for_function("document.querySelector('#msg-imp').textContent.includes('Importação cancelada')")
        self.assertEqual("{invalido", self.pg.evaluate("localStorage.getItem('meus_protocolos_evolucao_v1')"))
        self.assertEqual("Original", self.pg.evaluate("JSON.parse(localStorage.getItem('meus_protocolos_v1'))[0].nome"))

    def test_ficha_exibe_estado_das_fontes_e_dados_anteriores(self):
        dados = {"quando": 1795690800000, "ensaios": 10, "recrutando": 1,
                "artigosAno": 4, "revisoesAno": 1, "bula": None, "alertas": None,
                "fontesStatus": {
                    "clinicalTrials": {"status": "parcial", "tentadoEm": "2026-11-26T12:00:00Z",
                                       "ultimaConsultaCompletaEm": "2026-11-17T12:00:00Z"},
                    "pubmed": {"status": "ok", "tentadoEm": "2026-11-26T12:00:00Z",
                               "ultimaConsultaCompletaEm": "2026-11-26T12:00:00Z"},
                    "fda": {"status": "falha", "tentadoEm": "2026-11-26T12:00:00Z",
                            "ultimaConsultaCompletaEm": None},
                }}
        def responder(rota):
            resposta = rota.fetch()
            pagina, substituicoes = re.subn(
                r'<script type="application/json" id="dados-live-ficha">.*?</script>',
                lambda _: html_dados_embutidos("semaglutida", dados).strip(),
                resposta.text(), count=1,
            )
            if substituicoes != 1:
                raise AssertionError("Ficha estática sem dados incorporados; execute o build")
            rota.fulfill(response=resposta, body=pagina)
        self.ctx.route("**/fichas/semaglutida.html", responder)
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.pg.wait_for_function("document.querySelector('#resumo-auto').textContent.includes('Consulta parcial')")
        resumo = self.pg.locator("#resumo-auto").text_content()
        self.assertIn("Alguns dados podem ser de consultas anteriores", resumo)
        self.assertIn("17/11/2026", resumo)
        self.assertIn("Consulta concluída", resumo)
        risco = self.pg.locator("#riscos-auto").text_content()
        self.assertIn("Consulta falhou", risco)
        self.assertIn("Nenhum rótulo FDA está disponível", risco)
        self.assertNotIn("Nenhum rótulo FDA foi localizado", risco)
        self.assertIn("Consulta falhou", self.pg.locator("#status-regulatorio").text_content())
        self.assertIn("Estado da consulta não registrado", self.pg.locator("#status-regulatorio").text_content())
        self.assertIn("Estado da consulta não registrado", self.pg.evaluate("estadoColeta({}, 'fda')"))

    def test_ficha_estatica_usa_dados_embutidos_e_dinamica_compartilha_snapshot(self):
        self.ctx.add_init_script("""(() => {
            const original = window.fetch;
            window.requisicoesSnapshot = 0;
            window.fetch = (...args) => {
                if (typeof args[0] === 'string' && args[0] === 'dados/live-data.json') {
                    window.requisicoesSnapshot++;
                    return new Promise(resolve => setTimeout(resolve, 300)).then(() => original(...args));
                }
                return original(...args);
            };
        })()""")
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.pg.wait_for_function("document.querySelector('#resumo-auto section') !== null")
        self.pg.wait_for_function("document.querySelector('.live').textContent !== 'Carregando...'")
        self.assertEqual(0, self.pg.evaluate("window.requisicoesSnapshot"))
        self.pg.goto(self.base + "peptideo.html?p=janumet")
        self.pg.wait_for_function("document.querySelector('#resumo-auto section') !== null")
        self.pg.wait_for_function("document.querySelector('.live').textContent !== 'Carregando...'")
        self.assertEqual(1, self.pg.evaluate("window.requisicoesSnapshot"))

    def test_fluxos_principais_cabem_em_tela_pequena(self):
        self.pg.set_viewport_size({"width": 320, "height": 720})
        for pagina in ("index.html", "calculadora.html", "meus-protocolos.html",
                       "interacoes.html", "fichas/semaglutida.html"):
            with self.subTest(pagina=pagina):
                self.pg.goto(self.base + pagina)
                self.assertEqual(0, self.pg.evaluate("document.documentElement.scrollWidth - innerWidth"))
                for papel in ("button", "link", "textbox", "combobox"):
                    self.assertEqual(0, self.pg.get_by_role(papel, name="", exact=True).count(),
                                     f"{pagina}: {papel} sem nome acessível")

    def test_politica_de_conteudo_bloqueia_objeto_base_e_formulario_externos(self):
        self.ctx.close()
        self.ctx = self.navegador.new_context(viewport={"width": 390, "height": 800}, service_workers="block")
        self.pg = self.ctx.new_page()
        self.ctx.route("https://example.invalid/**", lambda rota: rota.abort())
        self.pg.goto(self.base + "index.html")
        self.pg.evaluate("""() => {
            window.violacoesTeste = [];
            document.addEventListener('securitypolicyviolation', e => window.violacoesTeste.push(e.effectiveDirective));
            const base = document.createElement('base');
            base.href = 'https://example.invalid/';
            document.head.prepend(base);
            const objeto = document.createElement('object');
            objeto.data = 'data:text/html,teste';
            document.body.append(objeto);
            const form = document.createElement('form');
            form.action = 'https://example.invalid/';
            document.body.append(form);
            form.submit();
            const inline = document.createElement('script');
            inline.textContent = 'window.inlineScriptExecutado = true';
            document.body.append(inline);
            const img = document.createElement('img');
            img.setAttribute('onerror', 'window.eventoInlineExecutado = true');
            img.dispatchEvent(new Event('error'));
            document.body.append(img);
        }""")
        self.pg.wait_for_function("""() =>
            ['base-uri', 'object-src', 'form-action', 'script-src-elem', 'script-src-attr']
              .every(x => window.violacoesTeste.includes(x))""")
        self.assertTrue(self.pg.evaluate("document.baseURI.startsWith(location.origin)"))
        self.assertFalse(self.pg.evaluate("window.inlineScriptExecutado || window.eventoInlineExecutado"))

    def test_falha_de_notificacao_nao_marca_lembrete_como_enviado(self):
        self.ctx.add_init_script("""(() => {
            window.Notification = class {
                static permission = "granted";
                constructor() { throw new Error("falha simulada"); }
            };
            navigator.serviceWorker.getRegistration = async () => undefined;
        })()""")
        self.pg.evaluate("""() => {
            const d = new Date();
            const data = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
            const hora = `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
            localStorage.setItem('notif_ativas_v1', '1');
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{id:'teste', nome:'Exemplo', status:'ativo',
                inicio:data, freq:'Diária', hora, diasSemana:[0,1,2,3,4,5,6]}]));
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.wait_for_function("document.querySelector('#notif-msg')?.textContent.includes('Não foi possível')")
        self.assertIsNone(self.pg.evaluate("localStorage.getItem('notif_enviadas_v1')"))
        self.assertIn("não é garantida", self.pg.locator("#notif-painel").inner_text())

    def test_notificacao_bem_sucedida_e_registrada_sem_duplicar(self):
        self.ctx.add_init_script("""(() => {
            window.notificacoesTeste = 0;
            window.Notification = class {
                static permission = "granted";
                constructor() { window.notificacoesTeste++; }
            };
            navigator.serviceWorker.getRegistration = async () => undefined;
        })()""")
        self.pg.evaluate("""() => {
            const d = new Date();
            const data = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
            const hora = `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
            localStorage.setItem('notif_ativas_v1', '1');
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{id:'teste', nome:'Exemplo', status:'ativo',
                inicio:data, freq:'Diária', hora, diasSemana:[0,1,2,3,4,5,6]}]));
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        self.pg.wait_for_function("JSON.parse(localStorage.getItem('notif_enviadas_v1') || '[]').length === 1")
        self.pg.evaluate("verificarNotificacoes()")
        self.assertEqual(1, self.pg.evaluate("window.notificacoesTeste"))

    def test_push_envia_somente_inscricao_e_horarios(self):
        origem = f"http://127.0.0.1:{self.servidor.server_port}"
        chave_publica = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
        solicitacoes = []
        cancelamentos = []

        def configurar_pagina(route):
            resposta = route.fetch()
            pagina = resposta.text().replace(
                '<meta name="push-api" content="">',
                '<meta name="push-api" content="https://push.example.test">',
                1,
            )
            route.fulfill(response=resposta, body=pagina)

        def responder_worker(route):
            requisicao = route.request
            cors = {
                "Access-Control-Allow-Origin": origem,
                "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type",
            }
            if requisicao.method == "OPTIONS":
                route.fulfill(status=204, headers=cors)
            elif requisicao.method == "GET":
                route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"},
                              body=json.dumps({"publicKey": chave_publica}))
            elif requisicao.method == "POST":
                solicitacoes.append(json.loads(requisicao.post_data))
                expira = int((datetime.now(timezone.utc) + timedelta(days=30)).timestamp() * 1000)
                route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"},
                              body=json.dumps({"ok": True, "expiresAt": expira}))
            elif requisicao.method == "DELETE":
                cancelamentos.append(json.loads(requisicao.post_data))
                route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"},
                              body=json.dumps({"ok": True}))
            else:
                route.fulfill(status=404, headers=cors, body="{}")

        self.ctx.add_init_script("""(() => {
            window.Notification = class {
                static permission = "granted";
                static requestPermission = async () => "granted";
            };
            window.PushManager = class {};
            const novaInscricao = {
                options: { applicationServerKey: null },
                toJSON: () => ({ endpoint: "https://fcm.googleapis.com/fcm/send/token-teste",
                    keys: { p256dh: "chave-teste", auth: "segredo-teste" } }),
                unsubscribe: async () => true
            };
            let inscricao = null;
            const registro = { pushManager: {
                getSubscription: async () => inscricao,
                subscribe: async opcoes => {
                    novaInscricao.options.applicationServerKey = opcoes.applicationServerKey;
                    inscricao = novaInscricao;
                    return inscricao;
                }
            }};
            Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: {
                register: async () => registro,
                ready: Promise.resolve(registro),
                getRegistration: async () => registro
            }});
        })()""")
        self.ctx.route("**/meus-protocolos.html", configurar_pagina)
        self.ctx.route("https://push.example.test/**", responder_worker)
        erros_console = []
        self.pg.on("pageerror", lambda erro: erros_console.append(str(erro)))
        self.pg.on("console", lambda mensagem: erros_console.append(mensagem.text) if mensagem.type == "error" else None)
        self.pg.evaluate("""() => {
            const d = new Date();
            const data = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{
                id: 'privado', nome: 'Nome privado de substância', dose: '999', unid: 'mg',
                obs: 'Observação privada', status: 'ativo', inicio: data, freq: 'Diária',
                hora: '23:59', diasSemana: [0,1,2,3,4,5,6]
            }]));
        }""")
        self.pg.goto(self.base + "meus-protocolos.html")
        botao_push = self.pg.locator("#notif-push")
        self.assertFalse(botao_push.is_disabled(), self.pg.locator("#notif-painel").inner_text())
        botao_push.click()
        self.pg.wait_for_timeout(1000)
        self.assertEqual(
            "1",
            self.pg.evaluate("localStorage.getItem('push_cloud_ativa_v1')"),
            f"{self.pg.locator('#notif-msg').inner_text()} | {erros_console}",
        )
        self.assertEqual(1, len(solicitacoes))
        corpo = solicitacoes[0]
        self.assertEqual({"subscription", "times"}, set(corpo))
        self.assertEqual({"endpoint", "keys"}, set(corpo["subscription"]))
        self.assertTrue(corpo["times"])
        self.assertTrue(all(isinstance(horario, int) for horario in corpo["times"]))
        serialized = json.dumps(corpo, ensure_ascii=False)
        self.assertNotIn("Nome privado de substância", serialized)
        self.assertNotIn("999", serialized)
        self.assertNotIn("Observação privada", serialized)
        self.pg.locator("#notif-push").click()
        self.pg.wait_for_function("localStorage.getItem('push_cloud_ativa_v1') === '0'")
        self.assertEqual(1, len(cancelamentos))
        self.assertEqual({"subscription"}, set(cancelamentos[0]))

    def test_alertas_de_protocolos_nao_afirmam_ausencia_de_aprovacao(self):
        self.pg.evaluate("""() => localStorage.setItem('meus_protocolos_v1', JSON.stringify([
            {id:'a', nome:'Antigo', slug:'item-removido', status:'ativo'},
            {id:'b', nome:'Antigo', slug:'item-removido', status:'ativo'}
        ]))""")
        self.pg.goto(self.base + "meus-protocolos.html")
        painel = self.pg.locator("#alertas-prot")
        self.assertIn("ausência de alerta não significa segurança", painel.inner_text())
        self.assertIn("Antigo", painel.inner_text())
        resultado = self.pg.evaluate("""() => {
            const p = PEPTIDES.find(x => x.fase !== 'Aprovado');
            return alertas([{id: 'teste', slug: slug(p.nome), nome: p.nome}]).join('');
        }""")
        self.assertIn("Situação regulatória a confirmar", resultado)
        self.assertNotIn("Itens sem aprovação como medicamento", resultado)
        self.pg.evaluate("""() => {
            localStorage.setItem('meus_protocolos_v1', JSON.stringify([{id:'a', nome:'Item não catalogado', status:'ativo'}]));
            desenhar();
        }""")
        self.assertIn("Nenhum alerta identificado", painel.inner_text())
        self.assertIn("ausência de alerta não significa segurança", painel.inner_text())

    def test_ficha_distingue_ausencia_de_falha_na_fonte(self):
        self.ctx.route("**/dados/bulas/index.json", lambda rota: rota.fulfill(json=[]))
        self.ctx.route("**/dados/estudos/index.json", lambda rota: rota.fulfill(status=503, body="erro"))
        self.ctx.route("**/dados/alvos-bio/index.json", lambda rota: rota.fulfill(json={"invalido": True}))
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.pg.locator("#bula-oficial .fonte-status").wait_for()
        self.pg.locator("#estudos-dose .fonte-status").wait_for()
        self.pg.locator("#alvos-bio .fonte-status").wait_for()
        self.assertIn("Nenhum registro disponível no acervo", self.pg.locator("#bula-oficial").inner_text())
        for seletor in ("#estudos-dose", "#alvos-bio"):
            self.assertIn("Não foi possível carregar", self.pg.locator(seletor).inner_text())

    def test_ficha_mostra_situacao_real_da_revisao(self):
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.assertIn("Conteúdo informativo. Consulte as fontes apresentadas nesta ficha", self.pg.locator("#pep-topo .revisao").inner_text())
        self.assertNotIn("Conteúdo atualizado em", self.pg.locator("#pep-topo").inner_text())
        self.assertIn("26/11/2026", self.pg.evaluate("datasFonte({data: '2026-11-26'})"))
        self.assertIn("data da consulta não informada", self.pg.evaluate("datasFonte({})"))
        marco = self.pg.evaluate("""() => {
            APROVACOES_AUTO['teste-marco'] = {
                fdaVerificadoEm: '2026-11-26',
                estudos: {foco: {inicio1: '2025-01-01'}}
            };
            const resultado = marcosOficiais('teste-marco')[0];
            delete APROVACOES_AUTO['teste-marco'];
            return resultado;
        }""")
        self.assertEqual("ClinicalTrials.gov", marco["fonte"])
        self.assertNotIn("atualizado", marco)

        self.ctx.route("**/dados/revisoes.js", lambda rota: rota.fulfill(
            content_type="application/javascript",
            body='const REVISOES = {"semaglutida": {"por": "Profissional de teste", "data": "2026-11-20"}};'
        ))
        self.pg.reload()
        self.assertIn("Profissional de teste", self.pg.locator("#pep-topo .revisao").inner_text())
        self.assertIn("20/11/2026", self.pg.locator("#pep-topo .revisao").inner_text())
        self.ctx.unroute("**/dados/revisoes.js")
        self.ctx.route("**/dados/revisoes.js", lambda rota: rota.fulfill(status=503, body="erro"))
        self.pg.reload()
        self.assertIn("Não foi possível verificar", self.pg.locator("#pep-topo .revisao").inner_text())

    def test_associacao_identifica_as_fontes_de_origem(self):
        self.pg.goto(self.base + "peptideo.html?p=janumet")
        self.assertIn("Associação automática: Anvisa e FDA", self.pg.locator("#pep-topo").inner_text())
        self.assertIn("Explorar alvos e cuidados", self.pg.locator("#associacao").inner_text())

    def test_revisao_anterior_nao_esconde_sinais_pendentes(self):
        self.ctx.route("**/dados/revisoes.js", lambda rota: rota.fulfill(
            content_type="application/javascript",
            body='const REVISOES = {"semaglutida": {"por": "Profissional de teste", "data": "2026-11-20"}};'
        ))
        estado = {"disponivel": True}
        def responder(rota):
            resposta = rota.fetch()
            sinal = ('<script type="application/json" id="sinais-ficha">'
                     '{"slug":"semaglutida","sinais":[{"data":"2026-11-26","tipo":"seguranca","texto":"Sinal de teste"}]}'
                     '</script>') if estado["disponivel"] else ""
            html, substituicoes = re.subn(
                r'<script type="application/json" id="sinais-ficha">.*?</script>',
                lambda _: sinal, resposta.text(), count=1, flags=re.S,
            )
            self.assertEqual(1, substituicoes)
            rota.fulfill(response=resposta, body=html)
        self.ctx.route("**/fichas/semaglutida.html", responder)
        self.pg.goto(self.base + "fichas/semaglutida.html")
        self.assertIn("Há sinais automáticos pendentes de revisão", self.pg.locator("#pep-topo").inner_text())
        estado["disponivel"] = False
        self.pg.reload()
        self.assertIn("Não foi possível verificar se há sinais pendentes", self.pg.locator("#pep-topo").inner_text())

    def test_fila_de_revisao_filtra_por_nome_e_tipo(self):
        self.ctx.route("**/dados/revisao-pendente.js", lambda rota: rota.fulfill(
            content_type="application/javascript",
            body='const REVISAO_PENDENTE = {'
                 '"semaglutida": [{"data": "2026-11-26", "tipo": "seguranca", "texto": "Sinal de teste"}],'
                 '"tirzepatida": [{"data": "2026-11-26", "tipo": "estudos", "texto": "Estudo de teste"}],'
                 '"janumet": [{"data": "2026-11-26", "tipo": "seguranca", "texto": "Sinal de teste"}]};'
        ))
        self.pg.goto(self.base + "revisao.html")
        self.assertIn("3 de 3", self.pg.locator("#contagem-revisao").inner_text())
        self.pg.get_by_label("Tipo de sinal").select_option("seguranca")
        self.assertIn("2 de 3", self.pg.locator("#contagem-revisao").inner_text())
        self.assertIn("Semaglutida", self.pg.locator("#lista-revisao").inner_text())
        self.assertEqual("peptideo.html?p=janumet", self.pg.get_by_role("link", name="Janumet").get_attribute("href"))
        self.pg.get_by_label("Buscar ficha").fill("tirzep")
        self.assertIn("Nenhuma ficha encontrada", self.pg.locator("#lista-revisao").inner_text())
        self.pg.get_by_label("Tipo de sinal").select_option("")
        self.assertIn("Tirzepatida", self.pg.locator("#lista-revisao").inner_text())

    def test_historico_distingue_consultas_sem_resposta_e_falha_de_carregamento(self):
        self.ctx.route("**/dados/live-data.json", lambda rota: rota.fulfill(json={
            "geradoEm": "2026-11-26T19:52:36Z",
            "execucoes": [{"concluidaEm": "2026-11-26T19:52:36Z", "status": "concluida_com_falhas",
                            "consultasSemResposta": 55}],
        }))
        self.pg.goto(self.base + "revisao.html")
        self.pg.locator("#log-coletas li").wait_for()
        self.assertIn("teve consultas sem resposta", self.pg.locator("#status-coleta").inner_text())
        self.assertIn("55 consultas sem resposta", self.pg.locator("#log-coletas").inner_text())
        self.assertIn("pode não aparecer aqui", self.pg.locator("main").inner_text())

        self.ctx.unroute("**/dados/live-data.json")
        self.ctx.route("**/dados/live-data.json", lambda rota: rota.fulfill(status=503, body="erro"))
        self.pg.reload()
        self.pg.wait_for_function("document.querySelector('#status-coleta').textContent.includes('Não foi possível carregar')")
        self.assertEqual("", self.pg.locator("#log-coletas").inner_text())
        self.assertIn("Não foi possível carregar", self.pg.locator("#qualidade-contagem").inner_text())
        self.assertTrue(self.pg.locator("#qualidade-fonte").is_disabled())

    def test_painel_de_fontes_filtra_coletas_incompletas_e_antigas(self):
        agora = datetime.now(timezone.utc)
        antiga = (agora - timedelta(days=10)).isoformat()
        recente = (agora - timedelta(days=1)).isoformat()
        self.ctx.route("**/dados/live-data.json", lambda rota: rota.fulfill(json={
            "geradoEm": agora.isoformat(),
            "itens": {
                "semaglutida": {"fontesStatus": {
                    "fda": {"status": "parcial", "ultimaConsultaCompletaEm": antiga},
                    "pubmed": {"status": "ok", "ultimaConsultaCompletaEm": recente},
                }},
                "tirzepatida": {"fontesStatus": {"fda": {"status": "falha"}}},
            },
        }))
        self.pg.goto(self.base + "revisao.html")
        self.pg.locator("#qualidade-fonte").select_option("fda")
        self.pg.locator("#qualidade-situacao").select_option("incompleta")
        self.assertIn("2 de 2", self.pg.locator("#qualidade-contagem").inner_text())
        self.assertIn("Consulta parcial", self.pg.locator("#qualidade-lista").inner_text())
        self.assertIn("Consulta falhou", self.pg.locator("#qualidade-lista").inner_text())
        self.pg.locator("#qualidade-situacao").select_option("desatualizada")
        self.assertIn("1 de 1", self.pg.locator("#qualidade-contagem").inner_text())
        self.assertIn("Semaglutida", self.pg.locator("#qualidade-lista").inner_text())
        self.pg.locator("#qualidade-situacao").select_option("desconhecida")
        self.assertIn("Tirzepatida", self.pg.locator("#qualidade-lista").inner_text())
        self.pg.locator("#qualidade-busca").fill("não encontrada")
        self.assertIn("Nenhuma consulta encontrada", self.pg.locator("#qualidade-lista").inner_text())

    def test_link_de_apoio_no_cabecalho_e_rodape(self):
        for pagina in ("index.html", "corpo.html"):
            self.pg.goto(self.base + pagina)
            link = self.pg.locator("#rodape .apoio-link")
            self.assertEqual("https://livepix.gg/guiapeptideos", link.get_attribute("href"))
            self.assertEqual("_blank", link.get_attribute("target"))
            self.assertIn("voluntária", self.pg.locator("#rodape .apoio-guia").inner_text())
            cabecalho = self.pg.locator("#topo .apoio-topo")
            self.assertEqual(link.get_attribute("href"), cabecalho.get_attribute("href"))
            self.assertEqual("_blank", cabecalho.get_attribute("target"))
            self.assertIn("noopener", cabecalho.get_attribute("rel"))

    def test_acoes_do_cabecalho_nao_cobrem_logo_ou_titulo(self):
        for largura in (320, 390, 760, 800, 959, 960, 1280):
            with self.subTest(largura=largura):
                self.pg.set_viewport_size({"width": largura, "height": 800})
                self.pg.goto(self.base + "index.html")
                self.pg.locator("#instalar-app").evaluate("(el) => el.hidden = false")
                seletores = (
                    "#instalar-app", ".apoio-topo", "#idioma-sel", "#tema",
                    ".logo-marca", "#topo h1",
                )
                caixas = []
                for seletor in seletores:
                    caixa = self.pg.locator(seletor).bounding_box()
                    self.assertIsNotNone(caixa, seletor)
                    self.assertGreaterEqual(caixa["x"], 0, seletor)
                    self.assertLessEqual(caixa["x"] + caixa["width"], largura, seletor)
                    caixas.append(caixa)
                for i, a in enumerate(caixas):
                    for j in range(i + 1, len(caixas)):
                        b = caixas[j]
                        sobrepoem = (
                            a["x"] < b["x"] + b["width"]
                            and b["x"] < a["x"] + a["width"]
                            and a["y"] < b["y"] + b["height"]
                            and b["y"] < a["y"] + a["height"]
                        )
                        self.assertFalse(sobrepoem, f"{seletores[i]} e {seletores[j]}")

    def test_convite_de_apoio_uma_vez_por_visita(self):
        self.pg.evaluate("sessionStorage.removeItem('apoio_exibido_v1')")
        self.pg.goto(self.base + "index.html")
        convite = self.pg.locator("#apoio-dialogo")
        convite.wait_for(state="visible", timeout=6000)
        self.assertIn("custos", convite.inner_text())
        self.assertIn("voluntária", convite.inner_text())
        link = convite.locator("a")
        self.assertEqual("https://livepix.gg/guiapeptideos", link.get_attribute("href"))
        self.assertEqual("_blank", link.get_attribute("target"))
        self.assertIn("noopener", link.get_attribute("rel"))
        self.ctx.route("https://livepix.gg/**", lambda rota: rota.fulfill(status=200, body="LivePix"))
        with self.pg.expect_popup() as nova_janela:
            link.click()
        destino = nova_janela.value
        destino.wait_for_load_state()
        self.assertEqual("https://livepix.gg/guiapeptideos", destino.url)
        destino.close()
        self.pg.goto(self.base + "corpo.html")
        self.pg.wait_for_timeout(3000)
        self.assertEqual(0, self.pg.locator("#apoio-dialogo").count())
        nova_aba = self.ctx.new_page()
        nova_aba.goto(self.base + "index.html")
        nova_aba.locator("#apoio-dialogo").wait_for(state="visible", timeout=6000)
        self.assertTrue(nova_aba.locator("#apoio-dialogo button").evaluate("(el) => document.activeElement === el"))
        nova_aba.keyboard.press("Escape")
        nova_aba.locator("#apoio-dialogo").wait_for(state="detached")
        self.assertEqual(0, nova_aba.locator("#apoio-dialogo").count())
        nova_aba.close()

    def test_convite_aguarda_boas_vindas_e_consentimento(self):
        self.pg.evaluate("""() => {
            sessionStorage.removeItem('apoio_exibido_v1');
            localStorage.removeItem('onb_v1');
            localStorage.removeItem('consent-ads');
        }""")
        self.pg.goto(self.base + "index.html")
        self.pg.locator("#onb").wait_for(state="visible")
        self.pg.wait_for_timeout(3000)
        self.assertEqual(0, self.pg.locator("#apoio-dialogo").count())
        self.pg.locator("#onb-pular").click()
        self.assertEqual(0, self.pg.locator("#apoio-dialogo").count())
        self.pg.locator("#c-nao").click()
        self.pg.locator("#apoio-dialogo").wait_for(state="visible", timeout=3000)
        self.pg.locator("#apoio-dialogo button").click()
        self.pg.locator("#apoio-dialogo").wait_for(state="detached")


if __name__ == "__main__":
    unittest.main()
