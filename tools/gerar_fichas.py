"""Gera uma pagina HTML estatica por item (fichas/<slug>.html) com o conteudo no proprio HTML (indexavel sem JavaScript).
Uso: python tools/gerar_fichas.py https://seusite.com  (chamado tambem por build.py)
Os dados vem do proprio site: um Edge headless executa os dados/data-*.js e despeja o catalogo em JSON (tools/_pep.json)."""
import re, sys, json, html, hashlib, shutil, subprocess, tempfile, unicodedata, pathlib, os
from datetime import datetime, timezone
from urllib.parse import quote

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from security_policy import aplicar_csp

CACHE = raiz / "tools" / "_pep.json"
NOME_SITE = "Guia de Peptídeos, Hormônios, Suplementos e Medicamentos"
SCRIPTS = ["dados/data.js", "dados/data-extra.js", "dados/data-timeline.js", "dados/data-mecanismos.js", "dados/data-alegacoes.js", "dados/data-mudancas.js",
           "dados/historico.js", "dados/aprovacoes.js", "dados/aprovacoes-formas.js", "dados/data-vias.js", "dados/data-alvos.js", "dados/data-farmaco.js", "dados/data-farmaco-formas.js", "dados/data-interacoes.js",
           "dados/data-detalhes.js", "dados/medicamentos.js", "js/core.js"]
MIN_MARCAS_FICHA = 5  # mesma regra de temFichaEstatica em js/core.js

def tem_ficha_estatica(p):
    """Itens do catálogo e formas agrupadas sempre; outros medicamentos exigem 5+ marcas."""
    if p.get("_forma") and p.get("_grupoAtivo"):
        return True
    if not p.get("_med"):
        return True
    return p["_med"] in ("farmaco", "biologico", "vitamina") and p.get("fase") != "Descontinuado" and len(p.get("_marcas") or []) >= MIN_MARCAS_FICHA

def slug(nome):
    s = unicodedata.normalize("NFD", nome.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def achar_edge():
    for c in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"]:
        if os.path.exists(c):
            return c
    return shutil.which("msedge") or shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium") or shutil.which("chromium-browser")

def despejar():
    edge = achar_edge()
    if not edge:
        return None
    tags = "".join(f'<script src="{s}"></script>' for s in SCRIPTS)
    pagina = raiz / "_dump.html"
    pagina.write_text('<!DOCTYPE html><html><head><meta charset="UTF-8"></head><body><pre id="o"></pre>' + tags +
                      '<script>if(typeof APROVACOES_FORMAS==="undefined"||!APROVACOES_FORMAS.formas)throw new Error("Dados regulatórios das formas indisponíveis");'
                      'const prepararForma=f=>{const p=f.grupoAtivo?porSlug(f.grupoAtivo):null;return Object.assign({},f,{grupoNome:p?.nome||f.grupoAtivo,regulatorio:fontesRegulatorias(f),regulatorioAtivo:p?fontesRegulatorias(p):[],farmacocinetica:dadosFarmacoForma(f),explicacao:explicacaoForma(f)});};'
                      'const prepararItem=p=>{const item=Object.assign({},p,{_marcas:marcasDe(p),_formas:(p._formas||[]).map(prepararForma),_forma:p._forma?prepararForma(p._forma):null});if(item._forma?.explicacao)item.oQueFaz=item._forma.explicacao;return item;};'
                      'document.getElementById("o").textContent="@@"+JSON.stringify({P:PEPTIDES.map(prepararItem),M:MECANISMOS,T:TERMO_EN})+"@@"</script></body></html>', encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory() as perfil:
            r = subprocess.run([edge, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", f"--user-data-dir={perfil}", "--virtual-time-budget=8000",
                                "--dump-dom", pagina.as_uri()], capture_output=True, timeout=90)
        saida = r.stdout.decode("utf-8", "replace")
        if not re.search(r'<pre id="o">@@', saida):
            print("AVISO: navegador sem saida util:", r.stderr.decode("utf-8", "replace")[-400:])
    finally:
        pagina.unlink(missing_ok=True)
    m = re.search(r'<pre id="o">@@(.*?)@@</pre>', saida, re.S)
    return json.loads(html.unescape(m.group(1))) if m else None

def carregar():
    hash_catalogo = hashlib.sha256()
    for caminho in SCRIPTS:
        hash_catalogo.update(caminho.encode("utf-8") + b"\0")
        hash_catalogo.update(hashlib.sha256((raiz / caminho).read_bytes()).digest())
    hash_catalogo.update(hashlib.sha256(pathlib.Path(__file__).read_bytes()).digest())
    assinatura = hash_catalogo.hexdigest()
    dados = despejar()
    if dados:
        dados["hashCatalogo"] = assinatura
        CACHE.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        return dados
    if CACHE.exists():
        dados = json.loads(CACHE.read_text(encoding="utf-8"))
        if dados.get("hashCatalogo") == assinatura:
            print("AVISO: usando cache tools/_pep.json (Edge indisponivel)")
            return dados
        raise SystemExit("Cache do catálogo desatualizado para os dados ou gerador; é necessário um navegador para regenerá-lo.")
    raise SystemExit("Sem navegador e sem cache: nao foi possivel ler o catalogo")

e = lambda t: html.escape(str(t or ""), quote=True)
en = lambda t: html.escape(str("—" if t is None else t), quote=True)
chips_fases = lambda d: '<span class="fases">' + "".join(f'<span class="fase-chip"><b>{en(d.get("fase" + str(n)))}</b> na fase {n}</span>' for n in (1, 2, 3)) + "</span>"

def html_dados_embutidos(slug_item, dados):
    conteudo = json.dumps({"slug": slug_item, "item": dados}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="dados-live-ficha">{conteudo}</script>\n'

def html_sinais_embutidos(slug_item, sinais):
    conteudo = json.dumps({"slug": slug_item, "sinais": sinais}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="sinais-ficha">{conteudo}</script>\n'


def html_resultados_estudos(dados):
    inicio = ('<section class="boas"><h2>Resultados estruturados de estudos</h2>'
              '<p>Dados organizados automaticamente a partir dos registros dos estudos. '
              'São estudos selecionados, não uma revisão completa; resultados não comprovam segurança nem efeito individual. '
              'Grupos podem receber combinações. Confirme análises e riscos na fonte. Textos do registro estão em inglês.</p>')
    if not dados:
        return inicio + '<p>Nenhum resultado estruturado disponível para esta ficha; isso não significa ausência de estudos.</p></section>'
    partes = [inicio, f'<p><small>Consulta registrada em: {e(dados["consultado_em"])}.</small></p>']
    for estudo in dados["estudos"]:
        nct = estudo["nct"]
        if not re.fullmatch(r"NCT\d{8}", nct):
            raise ValueError(f"Identificador de estudo inválido: {nct}")
        nivel = estudo.get("nivel_evidencia")
        if nivel not in (None, "humanos"):
            raise ValueError(f"Nível de evidência inválido: {nivel!r}")
        rotulo = "Estudo em humanos" if nivel == "humanos" else "Nível do estudo não classificado"
        partes.append(f'<details><summary>{e(nct)} — {e(estudo["titulo"])}</summary>'
                      f'<p><b>Nível deste registro:</b> {rotulo}. A classificação não avalia a qualidade do estudo nem comprova benefício.</p>'
                      f'<p><a href="https://clinicaltrials.gov/study/{nct}" target="_blank" rel="noopener">Ver registro original: {e(nct)}</a>'
                      f' · atualização do registro: {e(estudo["atualizado_em"] or "não informada")}</p>')
        if estudo.get("preservado"):
            partes.append(f'<p>Registro anterior preservado; não confirmado na seleção mais recente. Consulta original: {e(estudo.get("consultado_em_registro") or "não informada")}.</p>')
        partes.extend(f'<p>{e(linha)}</p>' for linha in estudo["linhas"])
        partes.append('</details>')
    return "".join(partes) + "</section>"


def html_duracao_forma(forma):
    dado = forma.get("farmacocinetica")
    if not isinstance(dado, dict) or not dado.get("texto"):
        return ('<p class="forma-farmacocinetica"><small><b>Duração / meia-vida:</b> Sem dado confiável específico para esta forma. '
                'Não inferimos a duração apenas pelo princípio ativo ou pelo éster; confira a bula da apresentação.</small></p>')
    fonte = (f' <a href="{e(dado["url"])}" target="_blank" rel="noopener">Fonte: {e(dado.get("fonte") or "bula oficial")}</a>'
             if dado.get("url") else "")
    return f'<p class="forma-farmacocinetica"><small><b>Duração / meia-vida:</b> {e(dado["texto"])}{fonte}</small></p>'

def html_explicacao_forma(forma):
    dado = forma.get("farmacocinetica")
    explicacao = forma.get("explicacao") or (dado.get("explicacao") if isinstance(dado, dict) else None)
    tipo = forma.get("tipo") or "forma relacionada"
    ativo = forma.get("grupoNome") or forma.get("grupoAtivo") or "princípio ativo relacionado"
    if not explicacao:
        explicacao = (
            "É uma modificação química do princípio ativo. O perfil de absorção e liberação depende da formulação e da via; "
            "não se pode inferir duração, meia-vida ou equivalência apenas pelo nome do éster."
            if slug(tipo) == "ester"
            else f"Esta forma ({tipo}) está agrupada com {ativo} na base consultada. Pode diferir em composição, via ou apresentação; "
                 "duração e situação regulatória não são inferidas sem fonte específica para esta forma."
        )
    return f'<p class="forma-explicacao"><small><b>Sobre esta forma:</b> {e(explicacao)}</small></p>'

def html_regulatorio_forma(forma):
    fontes = forma.get("regulatorio") or []
    fontes_ativo = forma.get("regulatorioAtivo") or []
    rotulos = {
        "autorizado": "Autorização localizada",
        "sem_registro": "Nenhum registro localizado na busca",
        "sem_registro_ativo": "Nenhum registro ativo localizado",
        "consulta_parcial": "Consulta parcial; não conclusiva",
        "falha": "Consulta falhou; situação atual não verificada",
        "retirado": "Autorização retirada",
        "nao_verificado": "Ainda não verificado",
    }

    def resumo(fontes):
        aprovadas = [x for x in fontes if x.get("situacao") == "autorizado"]
        negativas = [x for x in fontes if x.get("situacao") in ("sem_registro", "sem_registro_ativo", "retirado")]
        parciais = [x for x in fontes if x.get("situacao") == "consulta_parcial"]
        falhas = [x for x in fontes if x.get("situacao") == "falha"]
        pendentes = [x for x in fontes if x.get("situacao") == "nao_verificado"]
        if aprovadas:
            return ("Autorização localizada para produto com esta forma: " + ", ".join(x.get("orgao", "") for x in aprovadas)
                    + ("; há consulta(s) com falha" if falhas else ""))
        if negativas:
            texto = "Nenhuma autorização ativa localizada nas consultas concluídas (" + ", ".join(x.get("orgao", "") for x in negativas) + ")"
            if parciais:
                texto += f"; {len(parciais)} consulta(s) parcial(is)"
            if falhas:
                texto += f"; {len(falhas)} consulta(s) com falha"
            if pendentes:
                texto += f"; {len(pendentes)} autoridade(s) ainda não verificada(s)"
            return texto
        if parciais or falhas:
            return "Consulta parcial; situação regulatória desta forma não conclusiva"
        return "Situação regulatória desta forma ainda não verificada"

    def lista(fontes):
        itens = []
        for fonte in fontes:
            orgao = e(fonte.get("orgao"))
            url = fonte.get("url")
            if url:
                orgao = f'<a href="{e(url)}" target="_blank" rel="noopener">{orgao}</a>'
            situacao = e(rotulos.get(fonte.get("situacao"), "Consulta parcial; não conclusiva"))
            data = f' · {"tentativa" if fonte.get("situacao") == "falha" else "consulta"} em {e(str(fonte["data"])[:10])}' if fonte.get("data") else ""
            desde = f' · primeira aprovação localizada em {e(str(fonte["desde"])[:10])}' if fonte.get("desde") else ""
            detalhe = f' — {e(fonte["detalhe"])}' if fonte.get("detalhe") else ""
            itens.append(f"<li><b>{orgao}:</b> {situacao}{data}{desde}{detalhe}</li>")
        return "".join(itens)

    resumo_forma = resumo(fontes)
    aprovadas_ativo = [x for x in fontes_ativo if x.get("situacao") == "autorizado"]
    aprovadas_forma = [x for x in fontes if x.get("situacao") == "autorizado"]
    titulo = resumo_forma if aprovadas_forma else (
        "Ativo-base: autorização localizada em " + ", ".join(x.get("orgao", "") for x in aprovadas_ativo)
        + "; autorização desta forma não confirmada"
        + ("; há consulta(s) com falha" if any(x.get("situacao") == "falha" for x in fontes) else "")
        if aprovadas_ativo else resumo_forma
    )
    contexto_ativo = ""
    if any(x.get("situacao") != "nao_verificado" for x in fontes_ativo):
        nome_ativo = e(forma.get("grupoNome") or "princípio ativo relacionado")
        contexto_ativo = (f'<p><b>Princípio ativo ({nome_ativo}), como contexto — não comprova autorização desta apresentação:</b></p>'
                          f'<ul>{lista(fontes_ativo)}</ul>')
    return (f'<details class="forma-regulatoria"><summary>{e(titulo)}</summary><p><b>Esta forma:</b></p><ul>{lista(fontes)}</ul>{contexto_ativo}'
            '<small>Os resultados são específicos às fontes e aos nomes consultados. Um produto localizado não confirma todas as apresentações, vias ou indicações. '
            'O status do princípio ativo não é automaticamente atribuído à forma; ausência de resultado não prova ausência de autorização em outros países ou sob outros nomes.</small></details>')

def html_formas_relacionadas(p, slugs_estaticos, itens_por_slug=None):
    def quadro(principal):
        formas = principal.get("_formas") or []
        if not formas:
            return ""
        linhas = []
        for forma in formas:
            slug_filho = forma.get("slug")
            if slug_filho and slug_filho in slugs_estaticos:
                href = f"fichas/{slug_filho}.html"
            elif slug_filho:
                href = f"peptideo.html?p={slug_filho}"
            else:
                href = f'fichas/{slug(principal["nome"])}.html#forma-{slug(forma.get("id") or forma.get("nome") or "")}'
            farmaco = forma.get("farmacocinetica") or {}
            explicacao = forma.get("explicacao") or "Dados específicos sobre esta forma ainda não estão disponíveis."
            duracao = farmaco.get("texto") or "Sem dado confiável específico para esta forma."
            linhas.append(f'<tr><th scope="row"><a href="{e(href)}">{e(forma.get("nome"))}</a></th>'
                          f'<td>{e(explicacao)}</td><td>{e(duracao)}</td></tr>')
        return ('<div class="tabela-rolavel"><table class="comparacao"><caption>Diferenças entre formas</caption>'
                '<thead><tr><th scope="col">Forma</th><th scope="col">Características</th>'
                f'<th scope="col">Duração / meia-vida</th></tr></thead><tbody>{"".join(linhas)}</tbody></table></div>'
                '<p><small>Dados ausentes não significam que as formas sejam equivalentes. A duração pode depender da apresentação e da via.</small></p>')

    def linha(forma, slug_principal):
        identificador = "forma-" + slug(forma.get("id") or forma.get("nome") or "")
        slug_filho = forma.get("slug")
        if slug_filho and slug_filho in slugs_estaticos:
            href = f"fichas/{slug_filho}.html"
        elif slug_filho:
            href = f"peptideo.html?p={slug_filho}"
        else:
            href = f"fichas/{slug_principal}.html#{identificador}"
        dados = [forma.get("tipo")] if forma.get("tipo") else []
        if forma.get("vias"):
            dados.append("Vias registradas: " + ", ".join(forma["vias"]))
        if forma.get("marcas"):
            dados.append("Marcas registradas: " + ", ".join(forma["marcas"][:8]))
        if forma.get("ano"):
            dados.append("Primeira aprovação registrada: " + str(forma["ano"]))
        if forma.get("alerta"):
            dados.append("Alerta de caixa preta registrado no ChEMBL")
        fonte = (f'Nome na fonte: {e(forma["original"])}. ' if forma.get("original") else "")
        chembl = (f'ChEMBL <a href="https://www.ebi.ac.uk/chembl/compound_report_card/{quote(str(forma["chembl"]))}/" target="_blank" rel="noopener">{e(forma["chembl"])}</a>.' if forma.get("chembl") else "")
        return (f'<li id="{e(identificador)}"><a href="{e(href)}"><b>{e(forma.get("nome"))}</b></a>'
                f'{"<p>" + e(" · ".join(dados)) + "</p>" if dados else ""}<small>{fonte}{chembl}</small>'
                f'{html_explicacao_forma(forma)}{html_duracao_forma(forma)}{html_regulatorio_forma(forma)}</li>')

    if p.get("_formas"):
        itens = "".join(linha(f, slug(p["nome"])) for f in p["_formas"])
        return ('<section class="boas formas-relacionadas" id="formas-relacionadas"><h2>Formas relacionadas do mesmo princípio ativo</h2>'
                '<p>As formas abaixo permanecem identificadas separadamente porque podem diferir em composição, via e apresentação.</p>'
                f'{quadro(p)}<ul>{itens}</ul><p><small>Dados de molécula, vias, marcas, alertas e ano vêm do ChEMBL. Duração/meia-vida e situação regulatória são distinguidas por forma e ativo-base; a autorização do ativo-base não comprova a apresentação. Confira a bula do produto e os registros do órgão responsável.</small></p></section>')
    if p.get("_forma") and p.get("_grupoAtivo"):
        forma = p["_forma"]
        principal = p["_grupoAtivo"]
        item = linha(forma, principal)
        principal_item = (itens_por_slug or {}).get(principal, {})
        return (f'<section class="boas formas-relacionadas" id="forma-{e(slug(forma.get("id") or forma.get("nome") or ""))}"><h2>Forma relacionada</h2>'
                f'{quadro(principal_item)}<ul>{item}</ul><p><a href="fichas/{e(principal)}.html#forma-{e(slug(forma.get("id") or forma.get("nome") or ""))}">Ver todas as formas de {e(p.get("_grupoNome") or principal)}</a></p></section>')
    return ""

def html_contexto_ativo(p, principal):
    if not p.get("_grupoAtivo") or not principal or principal.get("_med"):
        return ""
    campos = [(titulo, principal.get(chave)) for titulo, chave in
              (("O que é", "oQueFaz"), ("O que se sabe", "beneficios"), ("Riscos", "riscos"))]
    campos = [(titulo, texto) for titulo, texto in campos if texto]
    if not campos:
        return ""
    nome = principal.get("_nomeExibicao") or principal["nome"]
    nome_forma = p.get("_nomeExibicao") or p["nome"]
    itens = "".join(f"<dt><b>{e(titulo)}</b></dt><dd>{e(texto)}</dd>" for titulo, texto in campos)
    return (f'<section class="boas contexto-ativo"><h2>Informações do princípio ativo</h2>'
            f'<p>As informações abaixo são da ficha de {e(nome)}, não uma avaliação específica de {e(nome_forma)}. '
            'Indicação, riscos e duração podem depender da apresentação; confira a bula desta forma.</p>'
            f'<dl>{itens}</dl><p><a href="fichas/{e(slug(principal["nome"]))}.html">Ver ficha e fontes de {e(nome)} →</a></p></section>')

def html_relacionados(p, itens_por_slug):
    relacionados = p.get("_relacionados") or []
    if not relacionados:
        return ""
    if any(s not in itens_por_slug for s in relacionados):
        raise ValueError(f'Ficha relacionada não encontrada para {p["nome"]}')
    grupo = [p] + [itens_por_slug[s] for s in relacionados]
    if all(item.get("_diferencaRelacionada") for item in grupo):
        linhas = []
        for item in grupo:
            nome = e(item["nome"])
            if item is not p:
                nome = f'<a href="fichas/{e(slug(item["nome"]))}.html">{nome}</a>'
            linhas.append(f'<tr><th scope="row">{nome}</th><td>{e(item["_diferencaRelacionada"])}</td></tr>')
        links = ('<div class="tabela-rolavel"><table class="comparacao"><caption>Diferenças principais</caption>'
                 '<thead><tr><th scope="col">Ficha</th><th scope="col">Como se distingue</th></tr></thead>'
                 f'<tbody>{"".join(linhas)}</tbody></table></div>')
    else:
        links = "<ul>" + "".join(f'<li><a href="fichas/{e(s)}.html">{e(itens_por_slug[s]["nome"])}</a></li>' for s in relacionados) + "</ul>"
    aviso = ('<p><small>Os nomes das formas podem se sobrepor nas fontes; a coleta automática está suspensa até permitir identificação específica.</small></p>') if p.get("_coletaAmbigua") else ""
    fonte = (f'<p><small><a href="{e(p["_fonteOficial"])}" target="_blank" rel="noopener">Avaliação da FDA de 2024</a>.</small></p>') if p.get("_fonteOficial") else ""
    return ('<section class="boas"><h2>Fichas relacionadas</h2>'
            '<p>Confira a identidade de cada substância ou forma; estudos, duração e situação regulatória não são automaticamente intercambiáveis.</p>'
            f'{links}{aviso}{fonte}</section>')


def html_identidade_consolidada(p, grupos, slugs_estaticos):
    membros = grupos.get(p.get("_identidadeConfirmada"), [])
    if len(membros) < 2:
        return ""
    registros = []
    for item in membros:
        campos = "".join(f'<p><b>{titulo}:</b> {e(item[chave])}</p>' for titulo, chave in (
            ("Situação registrada", "status"), ("O que faz", "oQueFaz"),
            ("Mecanismo", "mecanismo"), ("Benefícios", "beneficios"),
            ("Evidência", "evidencia"), ("Riscos", "riscos"), ("Contexto de uso", "protocolo")
        ) if item.get(chave))
        fontes = "; ".join(e(fonte) for fonte in item.get("fontes") or [])
        identificador = slug(item["nome"])
        url = f"fichas/{identificador}.html" if identificador in slugs_estaticos else f"peptideo.html?p={identificador}"
        registros.append(f'<details><summary>{e(item["nome"])}</summary>{campos}<p><b>Fontes:</b> {fontes}</p>'
                         f'<p><a href="{e(url)}">Abrir registro original de {e(item["nome"])}</a></p></details>')
    fonte = (f'<p><a href="{e(p["_identidadeFonte"])}" target="_blank" rel="noopener">'
             'Identidade verificada no ChEMBL</a></p>') if p.get("_identidadeFonte") else ""
    return ('<section class="boas"><h2>Registros de identidade consolidada</h2>'
            '<p>Os registros identificam o mesmo ativo. Cada registro mantém suas fontes, estudos, histórico e dados próprios; '
            'produtos e apresentações não são automaticamente equivalentes.</p>' + fonte + "".join(registros) + '</section>')

def html_visao_geral(p):
    forma = p.get("_forma")
    situacao = html_regulatorio_forma(forma) if forma else e(p.get("status") or "Situação não informada nesta ficha; consulte as fontes.")
    return (f'<section class="boas resumo-rapido" id="visao-geral"><h2>Visão geral</h2><dl>'
            f'<dt>O que é</dt><dd>{e(p.get("oQueFaz") or "Descrição não disponível nesta ficha.")}</dd>'
            f'<dt>O que se sabe</dt><dd>{e(p.get("beneficios") or "Os benefícios não foram organizados nesta ficha; consulte as fontes.")}</dd>'
            f'<dt>Situação regulatória</dt><dd>{situacao}</dd>'
            f'<dt>Atenção</dt><dd>{e(p.get("riscos") or "Os riscos não foram organizados nesta ficha; consulte a bula e um profissional de saúde.")}</dd>'
            '</dl></section>')

def registro_historico_forma(p):
    ano = (p.get("_forma") or {}).get("ano")
    historico = (f"O ChEMBL registra {ano} como ano da primeira aprovação desta forma."
                 if ano else "O ChEMBL registra esta forma no catálogo de medicamentos.")
    retirada = " O ChEMBL também registra retirada em pelo menos um país." if p.get("fase") == "Descontinuado" else ""
    return f"{historico}{retirada} Esse dado histórico não informa, por si só, a autorização atual em cada país, produto ou indicação."

def estado_coleta(dados, fonte):
    fontes = dados.get("fontesStatus")
    estado = fontes.get(fonte) if isinstance(fontes, dict) else None
    rotulos = {"ok": "Consulta concluída", "parcial": "Consulta parcial", "falha": "Consulta falhou"}
    if not isinstance(estado, dict) or estado.get("status") not in rotulos:
        return "<small>Estado da consulta não registrado; confira diretamente na fonte.</small>"
    tentativa = formatar_data_fonte(estado.get("tentadoEm"))
    completa = formatar_data_fonte(estado.get("ultimaConsultaCompletaEm"))
    aviso = "" if estado["status"] == "ok" else " Alguns dados podem ser de consultas anteriores ou estar indisponíveis."
    return (f'<small><b>{rotulos[estado["status"]]}</b>'
            f'{(" · tentativa: " + e(tentativa)) if tentativa else ""}'
            f'{(" · última consulta completa: " + e(completa)) if completa else " · última consulta completa não informada"}.'
            f'{aviso}</small>')

def html_resumo_auto(dados, termo):
    if not dados:
        return ""
    quando = dados.get("quando")
    data = datetime.fromtimestamp(quando / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if quando else "data não informada"
    termo_url = quote(termo)
    return (
        '<section class="boas atualizacao-auto"><h2>Resumo automático da pesquisa</h2>'
        f'<p>Coleta registrada em {e(data)}.</p><ul>'
        f'<li>ClinicalTrials.gov: {en(dados.get("ensaios"))} estudo(s) registrado(s); '
        f'{en(dados.get("recrutando"))} recrutando; atualização mais recente do registro: '
        f'{e(dados.get("ultimaAtualizacao") or "—")}.<br>{chips_fases(dados)}<br>{estado_coleta(dados, "clinicalTrials")}</li>'
        f'<li>PubMed: {en(dados.get("artigosAno"))} artigo(s) nos últimos 12 meses e '
        f'{en(dados.get("revisoesAno"))} revisão(ões) sistemática(s)/meta-análise(s).<br>{estado_coleta(dados, "pubmed")}</li></ul>'
        '<p><small>Busca textual por nome: os números descrevem atividade de pesquisa e não demonstram eficácia, benefício ou segurança.</small></p>'
        f'<p><small>Fontes: <a href="https://clinicaltrials.gov/search?term={termo_url}" target="_blank" rel="noopener">ClinicalTrials.gov</a> · '
        f'<a href="https://pubmed.ncbi.nlm.nih.gov/?term={termo_url}" target="_blank" rel="noopener">PubMed</a></small></p></section>'
    )

def formatar_data_fonte(valor):
    if isinstance(valor, (int, float)):
        return datetime.fromtimestamp(valor / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(valor, str):
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        except ValueError:
            return valor
    return ""

def html_status_auto(dados, termo):
    if not dados:
        return ""
    fontes = []
    fda = dados.get("fdaAprovacao")
    fda_verificado = dados.get("fdaVerificadoEm") or (dados.get("quando") if dados.get("fdaOk") else None)
    if fda:
        fontes.append(("FDA (EUA)", "aprovação localizada", ", ".join(fda.get("marcas", [])), "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=BasicSearch.process&searchterm=" + quote(termo), fda_verificado))
    elif fda_verificado:
        fontes.append(("FDA (EUA)", "nenhum registro de aprovação localizado nesta busca", "", "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=BasicSearch.process&searchterm=" + quote(termo), fda_verificado))
    else:
        fontes.append(("FDA (EUA)", "consulta ainda não verificada", "", "https://www.accessdata.fda.gov/scripts/cder/daf/", None))

    ema = dados.get("ema")
    ema_verificado = dados.get("emaVerificadoEm") or (dados.get("quando") if dados.get("emaVerificado") else None)
    if ema and ema.get("situacao") == "autorizado":
        fontes.append(("EMA (União Europeia)", "autorização localizada", ", ".join(ema.get("marcas", [])), ema.get("url") or "https://www.ema.europa.eu/en/medicines", ema_verificado))
    elif ema:
        fontes.append(("EMA (União Europeia)", "sem autorização ativa localizada", ", ".join(ema.get("marcas", [])), ema.get("url") or "https://www.ema.europa.eu/en/medicines", ema_verificado))
    elif ema_verificado:
        fontes.append(("EMA (União Europeia)", "nenhum registro localizado nesta busca", "", "https://www.ema.europa.eu/en/medicines", ema_verificado))
    else:
        fontes.append(("EMA (União Europeia)", "consulta ainda não verificada", "", "https://www.ema.europa.eu/en/medicines", None))

    anvisa = dados.get("anvisa")
    if anvisa:
        estado = {"autorizado": "registro ativo localizado", "sem_registro_ativo": "nenhum registro ativo localizado", "sem_registro": "nenhum registro localizado nesta busca"}.get(anvisa.get("situacao"), "consulta indisponível")
        produtos = ", ".join(f"{x.get('nome', '')} (registro {x.get('registro', '')})" for x in anvisa.get("registros", []))
        fontes.append(("Anvisa (Brasil)", estado, produtos, "https://consultas.anvisa.gov.br/#/medicamentos/", anvisa.get("verificadoEm")))
    else:
        fontes.append(("Anvisa (Brasil)", "consulta ainda não verificada", "", "https://consultas.anvisa.gov.br/#/medicamentos/", None))

    canada = dados.get("canada")
    if canada:
        estado = {"autorizado": "autorização localizada", "sem_registro_ativo": "nenhum registro ativo localizado", "sem_registro": "nenhum registro localizado nesta busca", "consulta_parcial": "consulta parcial; sem conclusão"}.get(canada.get("situacao"), "consulta indisponível")
        if canada.get("parcial") and canada.get("situacao") != "consulta_parcial":
            estado += " (consulta parcial)"
        produtos = ", ".join(f"{x.get('produto') or x.get('din')} ({x.get('situacao', '')})" for x in canada.get("registros", []))
        fontes.append(("Health Canada", estado, produtos, "https://health-products.canada.ca/dpd-bdpp/index-eng.jsp", canada.get("verificadoEm")))
    else:
        fontes.append(("Health Canada", "consulta ainda não verificada", "", "https://health-products.canada.ca/dpd-bdpp/index-eng.jsp", None))

    chaves_fontes = {"FDA (EUA)": "fda", "EMA (União Europeia)": "ema", "Anvisa (Brasil)": "anvisa", "Health Canada": "healthCanada"}
    linhas = "".join(
        f'<li><b>{e(orgao)}:</b> {e(estado)}{(" (verificado em " + e(formatar_data_fonte(data)) + ")") if data else ""}{": " + e(produtos) if produtos else ""} · '
        f'<a href="{e(url)}" target="_blank" rel="noopener">fonte oficial</a><br>{estado_coleta(dados, chaves_fontes[orgao])}</li>'
        for orgao, estado, produtos, url, data in fontes
    )
    estudos = ""
    if isinstance(dados.get("ensaios"), int) and dados["ensaios"] > 0:
        estudos = (
            f'<p>ClinicalTrials.gov: {en(dados.get("ensaios"))} estudo(s) com correspondência textual; '
            f'{en(dados.get("recrutando"))} recrutando.</p><p>{chips_fases(dados)} '
            f'<a href="https://clinicaltrials.gov/search?term={quote(termo)}" target="_blank" rel="noopener">Consultar estudos</a>.<br>{estado_coleta(dados, "clinicalTrials")}</p>'
        )
    return (
        '<section class="boas status-fontes"><h2>Situação nas fontes regulatórias</h2>'
        f'<ul>{linhas}</ul>{estudos}'
        '<p><small>Ausência de resultados não prova ausência de aprovação em outros países, indicações ou bases. '
        'As buscas usam correspondência exata de ingrediente e não cobrem todas as autoridades do mundo. '
        'Anvisa e Health Canada consultam bases de medicamentos, não todos os suplementos.</small></p></section>'
    )

def html_riscos_auto(dados, termo):
    if not dados:
        return ""
    bula = dados.get("bula")
    alertas = dados.get("alertas")
    itens = []
    if bula:
        caixa = "inclui alerta em caixa preta" if bula.get("caixaPreta") else "não inclui alerta em caixa preta"
        itens.append(f'<li>Rótulo FDA consultado (atualizado em {e(bula.get("atualizada") or "data não informada")}): {caixa}.<br>{estado_coleta(dados, "fda")}</li>')
    else:
        itens.append(f'<li>Nenhum rótulo FDA está disponível neste registro; isso não indica ausência de riscos.<br>{estado_coleta(dados, "fda")}</li>')
    if isinstance(alertas, dict):
        total = alertas.get("total", 0)
        itens.append(f'<li>openFDA: {en(total)} recall(s) correspondentes nos últimos 3 anos.</li>')
        for r in (alertas.get("recentes") or [])[:3]:
            itens.append(
                f'<li>{e(r.get("data"))} · {e(r.get("classe"))} · {e(r.get("empresa"))}: '
                f'{e(r.get("motivo"))} <small>{e(r.get("produto"))}</small></li>'
            )
    else:
        itens.append('<li>Dados de recall da FDA indisponíveis nesta coleta.</li>')
    if dados.get("segurancaAno") is not None:
        itens.append(f'<li>PubMed: {en(dados.get("segurancaAno"))} publicação(ões) encontradas com termos de segurança nos últimos 12 meses.</li>')
    itens.append(f'<li>PubMed: {estado_coleta(dados, "pubmed")}</li>')
    termo_url = quote(termo)
    return (
        '<section class="boas atualizacao-auto aviso-det"><h2>Atualização automática de riscos e segurança</h2>'
        f'<ul>{"".join(itens)}</ul>'
        '<p><small>Os resultados são buscas por nome e podem se referir a formulações ou lotes específicos. '
        'Ausência de resultados não significa ausência de risco; consulte a bula da apresentação específica.</small></p>'
        f'<p><small>Fontes: <a href="https://open.fda.gov/data/drug/label/" target="_blank" rel="noopener">rótulos FDA</a> · '
        f'<a href="https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts" target="_blank" rel="noopener">recalls FDA</a> · '
        f'<a href="https://pubmed.ncbi.nlm.nih.gov/?term={termo_url}" target="_blank" rel="noopener">PubMed</a></small></p></section>'
    )

def gerar(site):
    bruto = carregar()
    itens = bruto["P"] if isinstance(bruto, dict) else bruto
    familias = bruto.get("M", []) if isinstance(bruto, dict) else []
    termos_en = bruto.get("T", {}) if isinstance(bruto, dict) else {}
    arquivo_live = raiz / "dados" / "live-data.json"
    live = json.loads(arquivo_live.read_text(encoding="utf-8")) if arquivo_live.exists() else {}
    dados_live = live.get("itens", {})
    arquivo_sinais = (raiz / "dados" / "revisao-pendente.js").read_text(encoding="utf-8")
    trecho_sinais = re.search(r"const REVISAO_PENDENTE\s*=\s*(\{.*\})\s*;\s*$", arquivo_sinais, re.S)
    if not trecho_sinais:
        raise ValueError("Dados de revisão pendente em formato inválido")
    sinais = json.loads(trecho_sinais.group(1))
    if not isinstance(sinais, dict):
        raise ValueError("Dados de revisão pendente devem ser um objeto")
    pasta_resultados = raiz / "dados" / "resultados-estudos"
    indice_resultados = json.loads((pasta_resultados / "index.json").read_text(encoding="utf-8"))
    if not isinstance(indice_resultados, list):
        raise ValueError("Índice de resultados estruturados inválido")
    slugs_resultados = set(indice_resultados)
    modelo = (raiz / "peptideo.html").read_text(encoding="utf-8")
    resto = modelo[modelo.index('<header id="topo">'):]
    resto = re.sub(r'\n?<!--seo-->.*?<!--/seo-->', "", resto, flags=re.S)
    por_id = {slug(item["nome"]): item for item in itens}
    contagem_ids = {}
    for item in itens:
        identificador = slug(item["nome"])
        contagem_ids[identificador] = contagem_ids.get(identificador, 0) + 1
    grupos = {}
    for item in itens:
        grupo = item.get("_identidadeConfirmada")
        if grupo is None:
            continue
        principal = por_id.get(grupo) if isinstance(grupo, str) else None
        if (not principal or principal.get("_identidadeConfirmada") != grupo
                or contagem_ids.get(slug(item["nome"])) != 1 or contagem_ids.get(grupo) != 1
                or any(item.get(k) or principal.get(k) for k in ("_forma", "_coletaAmbigua", "_desambiguacao", "combo"))):
            raise ValueError(f'Identidade confirmada inválida: {item["nome"]}')
        grupos.setdefault(grupo, []).append(item)
    (raiz / "fichas").mkdir(exist_ok=True)
    for f in (raiz / "fichas").glob("*.html"):
        f.unlink()
    ordenados, vistos_slug = [], set()
    for p in sorted(itens, key=lambda p: p["nome"].lower()):
        if tem_ficha_estatica(p) and slug(p["nome"]) not in vistos_slug:
            vistos_slug.add(slug(p["nome"]))
            ordenados.append(p)
    slugs_estaticos = {slug(p["nome"]) for p in ordenados}
    itens_por_slug = {}
    for item in itens:
        itens_por_slug.setdefault(slug(item["nome"]), item)
    for i, p in enumerate(ordenados):
        s = slug(p["nome"])
        termo_busca = termos_en.get(p["nome"]) or p["nome"]
        url = f"{site}/fichas/{s}.html"
        marcas = p.get("_marcas") or []
        nome = p.get("_nomeExibicao") or p["nome"]
        fase_desc = "" if p.get("_forma") else f' Fase: {p.get("fase", "")}.'
        desc = f'{nome}: {p.get("oQueFaz", "")}{fase_desc}{" Nomes comerciais: " + ", ".join(marcas[:6]) + "." if marcas else ""} Conteúdo educativo.'.strip()
        titulo = f'{nome} — o que é, evidências e riscos | {NOME_SITE}'
        card = f"{site}/cards/{s}.png" if (raiz / "cards" / f"{s}.png").exists() else f"{site}/icons/og-logo.png"
        ld = [
            {"@context": "https://schema.org", "@type": "MedicalWebPage", "name": nome, "description": desc, "inLanguage": "pt-BR",
             "url": url, "isPartOf": {"@type": "WebSite", "name": NOME_SITE, "url": f"{site}/"}, "about": {"@type": "Drug", "name": nome}},
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Início", "item": f"{site}/index.html"},
                {"@type": "ListItem", "position": 2, "name": p.get("categoria", ""), "item": f"{site}/index.html"},
                {"@type": "ListItem", "position": 3, "name": nome, "item": url}]},
        ]
        secs = [("O que faz", "oQueFaz"), ("Mecanismo de ação", "mecanismo"), ("Benefícios observados nos estudos", "beneficios"),
                ("Nível de evidência", "evidencia"), ("Riscos", "riscos"), ("Protocolo / contexto de uso", "protocolo")]
        blocos = []
        atualizado = None if p.get("_desambiguacao") or p.get("_coletaAmbigua") else dados_live.get(s)
        for t, k in secs:
            if p.get(k):
                blocos.append(f"<section class=\"boas\"><h2>{t}</h2><p>{e(p.get(k))}</p></section>")
            if t == "Benefícios observados nos estudos":
                blocos.append(html_resumo_auto(atualizado, termo_busca))
                arq_resultado = pasta_resultados / f"{s}.json"
                resultado = json.loads(arq_resultado.read_text(encoding="utf-8")) if s in slugs_resultados and not p.get("_coletaAmbigua") else None
                blocos.append(html_resultados_estudos(resultado))
            elif t == "Riscos":
                blocos.append(html_riscos_auto(atualizado, termo_busca))
        corpo = "".join(blocos)
        fontes = "".join(f'<li><a href="{e(x)}">{e(x)}</a></li>' if x.startswith(("https://doi.org/", "https://clinicaltrials.gov/study/"))
                         else f"<li>{e(x)}</li>" for x in p.get("fontes", []) or [])
        formas = html_formas_relacionadas(p, slugs_estaticos, itens_por_slug)
        ant = ordenados[i - 1] if i else None
        prox = ordenados[i + 1] if i + 1 < len(ordenados) else None
        nav = "".join([f'<a href="fichas/{slug(ant["nome"])}.html">← {e(ant.get("_nomeExibicao") or ant["nome"])}</a>' if ant else "<span></span>",
                       f'<a href="fichas/{slug(prox["nome"])}.html">{e(prox.get("_nomeExibicao") or prox["nome"])} →</a>' if prox else ""])
        estatico = (f'<div id="conteudo"><nav class="migalhas"><a href="index.html">Catálogo</a> › {e(p.get("categoria"))} › {e(nome)}</nav>'
                    f'<article class="pagina-pep"><h1 class="titulo-pep">{e(nome)}</h1>'
                    f'<p><span class="tag">{e(p.get("categoria"))}</span> <span class="tag">{e("Forma relacionada" if p.get("_forma") else p.get("fase"))}</span></p>'
                    f'<p><b>{"Registro histórico (ChEMBL)" if p.get("_forma") else "Status do catálogo"}:</b> {e(registro_historico_forma(p) if p.get("_forma") else p.get("status"))}</p>'
                    + (f'<p><b>Nomes comerciais:</b> {e(", ".join(marcas))}</p>' if marcas else "")
                    + html_visao_geral(p)
                    + f'{html_status_auto(atualizado, termo_busca) if not p.get("_forma") else ""}{formas}{html_contexto_ativo(p, itens_por_slug.get(p.get("_grupoAtivo")))}{html_identidade_consolidada(p, grupos, slugs_estaticos)}{html_relacionados(p, itens_por_slug)}{corpo}'
                    f'<section class="boas"><h2>Fontes</h2><ul>{fontes}</ul></section>'
                    f'<p><small>Conteúdo educativo, não é orientação médica. Veja a <a href="sobre.html">metodologia e a política editorial</a>.</small></p>'
                    f'</article><p class="prox-ant">{nav}</p></div>')
        if p.get("_desambiguacao"):
            estatico = (f'<div id="conteudo"><article class="pagina-pep"><h1>Ipamorelina e CJC-1295</h1>'
                        '<p>Este endereço antigo reunia substâncias diferentes. Escolha a ficha correspondente; '
                        'o nome CJC-1295 pode designar formas com ou sem DAC.</p>'
                        f'{html_relacionados(p, itens_por_slug)}</article></div>')
            ld[0].pop("about", None)
        cab = (f'<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta http-equiv="Content-Security-Policy" content="object-src &#39;none&#39;; base-uri &#39;self&#39;; form-action &#39;self&#39;">\n<base href="../">\n'
               f'<title>{e(titulo)}</title>\n<meta name="description" content="{e(desc)}">\n'
               '<link rel="manifest" href="manifest.webmanifest">\n<meta name="theme-color" content="#1f3a5f">\n'
               '<link rel="icon" href="icons/icon-192.png">\n<link rel="apple-touch-icon" href="icons/icon-192.png">\n<link rel="stylesheet" href="style.css">\n'
               f'<meta name="site-root" content="{e(site)}">\n<link rel="canonical" href="{url}">\n'
               f'<meta property="og:type" content="article">\n<meta property="og:site_name" content="{e(NOME_SITE)}">\n<meta property="og:locale" content="pt_BR">\n'
               f'<meta property="og:title" content="{e(titulo)}">\n<meta property="og:description" content="{e(desc)}">\n<meta property="og:url" content="{url}">\n'
               f'<meta property="og:image" content="{card}">\n<meta name="twitter:card" content="summary_large_image">\n<meta name="twitter:image" content="{card}">\n'
               + "".join(f'<script type="application/ld+json" data-seo="1">{json.dumps(o, ensure_ascii=False).replace("<", "\\u003c")}</script>\n' for o in ld) + "</head>\n")
        corpo_pag = resto.replace('<div id="conteudo"></div>', estatico, 1)
        corpo_pag = corpo_pag.replace("<body>", "", 1)
        corpo_pag = corpo_pag.replace('<script defer src="dados/revisao-pendente.js"></script>\n', "")
        if not p.get("_forma") and not p.get("_formas"):
            corpo_pag = corpo_pag.replace('<script defer src="dados/aprovacoes-formas.js"></script>\n', "")
        pag = cab + "<body>\n" + html_dados_embutidos(s, atualizado) + html_sinais_embutidos(s, sinais.get(s, [])) + corpo_pag
        (raiz / "fichas" / f"{s}.html").write_text(aplicar_csp(pag), encoding="utf-8")
    print(f"{len(ordenados)} fichas estaticas geradas")
    comps = gerar_comparacoes(site, ordenados, familias)
    return [slug(p["nome"]) for p in ordenados], comps

def gerar_comparacoes(site, itens, familias):
    """Compara pares da mesma família e preserva endereços históricos após reclassificação."""
    por_nome = {p["nome"]: p for p in itens}
    (raiz / "comparar").mkdir(exist_ok=True)
    for f in (raiz / "comparar").glob("*.html"):
        f.unlink()
    modelo = (raiz / "peptideo.html").read_text(encoding="utf-8")
    resto = modelo[modelo.index('<header id="topo">'):]
    resto = re.sub(r'\n?<!--seo-->.*?<!--/seo-->', "", resto, flags=re.S)
    resto = resto.replace('<script defer src="dados/aprovacoes-formas.js"></script>\n', "")
    vistos, feitos = set(), []
    historicas = {
        ("benfotiamina", "biotina-vitamina-b7"),
        ("benfotiamina", "riboflavina-vitamina-b2"),
        ("benfotiamina", "vitamina-b5-acido-pantotenico"),
    }
    campos = [("Categoria", "categoria"), ("Fase", "fase"), ("Status regulatório", "status"), ("O que faz", "oQueFaz"),
              ("Mecanismo", "mecanismo"), ("Evidência", "evidencia"), ("Riscos", "riscos")]
    for fam in familias:
        if fam.get("id") == "peptideos-terapeuticos":
            continue
        membros = [por_nome[n] for n in fam.get("peptideos", []) if n in por_nome]
        for i, a in enumerate(membros):
            for b in membros[i + 1:]:
                sa, sb = sorted([slug(a["nome"]), slug(b["nome"])])
                if "Aprovado" not in (a.get("fase"), b.get("fase")) and (sa, sb) not in historicas:
                    continue
                if (sa, sb) in vistos:
                    continue
                vistos.add((sa, sb))
                x, y = (a, b) if slug(a["nome"]) == sa else (b, a)
                arq = f"comparar/{sa}-vs-{sb}.html"
                url = f"{site}/{arq}"
                titulo = f'{x["nome"]} vs {y["nome"]}: diferenças, evidências e riscos | {NOME_SITE}'
                desc = f'Comparação educativa entre {x["nome"]} e {y["nome"]} ({fam["nome"]}): fase, status regulatório, mecanismo, evidência e riscos.'
                linhas = "".join(f'<tr><th>{t_}</th><td>{e(x.get(k))}</td><td>{e(y.get(k))}</td></tr>' for t_, k in campos)
                corpo = (f'<div id="conteudo"><nav class="migalhas"><a href="index.html">Catálogo</a> › Comparações › {e(x["nome"])} vs {e(y["nome"])}</nav>'
                         f'<article class="pagina-pep"><h1 class="titulo-pep">{e(x["nome"])} vs {e(y["nome"])}</h1>'
                         f'<p>Ambos pertencem à família <b>{e(fam["nome"])}</b>. Veja abaixo como se diferenciam; o conteúdo é educativo e não é orientação médica.</p>'
                         f'<div class="tabela-rolavel"><table class="comparacao"><thead><tr><th></th><th><a href="fichas/{sa if x is a else sb}.html">{e(x["nome"])}</a></th>'
                         f'<th><a href="fichas/{sb if x is a else sa}.html">{e(y["nome"])}</a></th></tr></thead><tbody>{linhas}</tbody></table></div>'
                         f'<p><a href="comparar.html?a={slug(x["nome"])}&amp;b={slug(y["nome"])}">Abrir no comparador interativo</a> · '
                         f'<a href="fichas/{slug(x["nome"])}.html">Ficha de {e(x["nome"])}</a> · <a href="fichas/{slug(y["nome"])}.html">Ficha de {e(y["nome"])}</a></p>'
                         f'</article></div>')
                ld = {"@context": "https://schema.org", "@type": "WebPage", "name": titulo, "description": desc, "inLanguage": "pt-BR", "url": url}
                cab = (f'<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta http-equiv="Content-Security-Policy" content="object-src &#39;none&#39;; base-uri &#39;self&#39;; form-action &#39;self&#39;">\n<base href="../">\n'
                       f'<title>{e(titulo)}</title>\n<meta name="description" content="{e(desc)}">\n'
                       '<link rel="manifest" href="manifest.webmanifest">\n<meta name="theme-color" content="#1f3a5f">\n<link rel="icon" href="icons/icon-192.png">\n<link rel="stylesheet" href="style.css">\n'
                       f'<link rel="canonical" href="{url}">\n<meta property="og:type" content="article">\n<meta property="og:title" content="{e(titulo)}">\n'
                       f'<meta property="og:description" content="{e(desc)}">\n<meta property="og:url" content="{url}">\n<meta property="og:image" content="{site}/icons/og-logo.png">\n'
                       f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n</head>\n')
                pag = resto.replace('<div id="conteudo"></div>', corpo, 1).replace("<body>", "", 1)
                pag = re.sub(r'<script(?: defer)? src="(?:js/)?peptideo\.js"></script>', '', pag)
                (raiz / arq).write_text(aplicar_csp(cab + "<body>\n" + pag), encoding="utf-8")
                feitos.append(arq)
    legado = "ipamorelina-cjc-1295"
    alternativas = ("ipamorelina", "cjc-1295-com-dac", "cjc-1295-sem-dac")
    por_slug = {slug(p["nome"]): p for p in itens}
    for outro in ("anamorelina", "hormonio-do-crescimento-somatropina", "macimorelina",
                  "mecasermina-igf-1-recombinante", "pegvisomanto", "tesamorelina"):
        if outro not in por_slug or not all(s in por_slug for s in alternativas):
            raise ValueError(f"Fichas necessárias à comparação antiga não encontradas: {outro}")
        a, b = sorted((legado, outro))
        nome = por_slug[outro]["nome"]
        opcoes = "".join(
            f'<li><a href="comparar.html?a={outro}&amp;b={s}">{e(por_slug[s]["nome"])} e {e(nome)}</a></li>'
            for s in alternativas
        )
        corpo = (f'<div id="conteudo"><article class="pagina-pep"><h1>Comparação com {e(nome)}</h1>'
                 '<p>Esta comparação antiga usava um nome que reunia substâncias distintas. Escolha a ficha correta:</p>'
                 f'<ul>{opcoes}</ul><p><a href="fichas/{legado}.html">Entenda a separação das fichas</a></p>'
                 '</article></div>')
        cab = ('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="UTF-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1">'
               '<meta name="robots" content="noindex,follow"><base href="../">'
               f'<title>Comparação com {e(nome)} | {NOME_SITE}</title>'
               '<link rel="stylesheet" href="style.css"></head>')
        pag = resto.replace('<div id="conteudo"></div>', corpo, 1).replace("<body>", "", 1)
        pag = re.sub(r'<script(?: defer)? src="(?:js/)?peptideo\.js"></script>', '', pag)
        (raiz / "comparar" / f"{a}-vs-{b}.html").write_text(aplicar_csp(cab + "<body>\n" + pag), encoding="utf-8")
    print(f"{len(feitos)} paginas de comparacao geradas")
    return feitos

if __name__ == "__main__":
    gerar((sys.argv[1] if len(sys.argv) > 1 else "https://fagnerme.github.io/guiapeptideos").rstrip("/"))
