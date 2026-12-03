"""Gera sitemap.xml e robots.txt. Uso: python tools/build.py https://seusite.com"""
import re, sys, time, unicodedata, pathlib
_inicio = time.time()
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

raiz = pathlib.Path(__file__).resolve().parent.parent
site = (sys.argv[1] if len(sys.argv) > 1 else "https://fagnerme.github.io/guiapeptideos").rstrip("/")

def slug(nome):
    s = unicodedata.normalize("NFD", nome.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

texto = (raiz / "dados" / "data.js").read_text(encoding="utf-8")
nomes = re.findall(r'^\s*nome: "([^"]+)"', texto, re.M) + re.findall(r'^P\("([^"]+)"', texto, re.M)

import publicar_resultados
publicar_resultados.gerar()
import gerar_fichas
fichas, comps = gerar_fichas.gerar(site)
import gerar_api
gerar_api.gerar()
paginas = ["index.html", "privacidade.html"] + [f"fichas/{s}.html" for s in fichas] + comps
for extra in ["api/index.html", "comparar.html", "aprender.html", "quiz.html", "linha-do-tempo.html", "novidades.html", "sobre.html",
              "buscar.html", "grafo.html", "mecanismos.html", "alegacoes.html", "seguranca.html", "estatisticas.html",
              "alertas.html", "mudancas.html", "revisao.html", "glossario.html", "consulta.html", "calculadora.html", "meus-protocolos.html", "como-usar.html", "quiz-familias.html",
              "leituras.html", "favoritos.html", "alvos.html", "corpo.html", "interacoes.html", "duracao.html", "classes.html", "sinais.html"]:
    if (raiz / extra).exists():
        paginas.append(extra)

paginas += [f"alvo.html?a={k}" for k in re.findall(r'^  "([a-z0-9-]+)": \{ nome', (raiz / "dados" / "data-alvos.js").read_text(encoding="utf-8"), re.M)]

urls = "\n".join(f"  <url><loc>{site}/{p.replace('&', '&amp;')}</loc></url>" for p in paginas)
(raiz / "sitemap.xml").write_text(
    f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}\n</urlset>\n',
    encoding="utf-8")
(raiz / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n", encoding="utf-8")
print(f"{len(paginas)} URLs no sitemap")



# Injeta canonical, Open Graph, Twitter Card e JSON-LD (WebSite/Organization) no <head> de cada HTML.
import html as _h, json as _j
def _meta(t, nome):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % nome, t)
    return m.group(1) if m else ""
for f in sorted(raiz.glob("*.html")):
    if f.name.startswith(("ficha-", "comparar-")):
        continue
    t = f.read_text(encoding="utf-8")
    t = re.sub(r'\n?<!--seo-->.*?<!--/seo-->', "", t, flags=re.S)
    tit = re.search(r"<title>(.*?)</title>", t, re.S)
    if not tit:
        continue
    tit = tit.group(1).strip()
    desc = _meta(t, "description")
    url = f"{site}/{f.name}"
    nome_site = gerar_fichas.NOME_SITE
    blocos = [
        f'<meta name="site-root" content="{site}">',
        f'<link rel="canonical" href="{url}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{_h.escape(nome_site)}">',
        '<meta property="og:locale" content="pt_BR">',
        f'<meta property="og:title" content="{tit}">',
        f'<meta property="og:description" content="{desc}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{site}/icons/og-logo.png">',
        '<meta name="twitter:card" content="summary">',
    ]
    if f.name == "index.html":
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": nome_site, "url": f"{site}/", "inLanguage": "pt-BR",
               "potentialAction": {"@type": "SearchAction", "target": f"{site}/buscar.html?q={{search_term_string}}", "query-input": "required name=search_term_string"}},
              {"@context": "https://schema.org", "@type": "Organization", "name": nome_site, "url": f"{site}/", "logo": f"{site}/icons/icon-512.png"}]
        blocos += [f'<script type="application/ld+json">{_j.dumps(o, ensure_ascii=False)}</script>' for o in ld]
    t = t.replace("</head>", "<!--seo-->\n" + "\n".join(blocos) + "\n<!--/seo-->\n</head>", 1)
    f.write_text(t, encoding="utf-8")
print("SEO injetado em", len(list(raiz.glob("*.html"))), "paginas")

# Desempenho: scripts com defer (nao bloqueiam a renderizacao) e traducoes (~800 KB) so baixadas quando o idioma nao e portugues.
LOADER = '<script>/*i18n-lazy*/if((localStorage.getItem("lang")||"pt")!=="pt")document.write(\'<script src="dados/i18n-conteudo.js"><\\/script><script src="dados/i18n-detalhes.js"><\\/script><script src="dados/i18n-paginas.js"><\\/script>\')</script>'
# js/ = codigo das paginas; dados/ = catalogo e arquivos gerados pelas coletas.
LOCAL = {f.name: f"{pasta}/{f.name}" for pasta in ("js", "dados") for f in (raiz / pasta).glob("*.js")}
PAGINAS_HTML = sorted(raiz.glob("*.html")) + sorted((raiz / "fichas").glob("*.html")) + sorted((raiz / "comparar").glob("*.html"))
for f in PAGINAS_HTML:
    t = f.read_text(encoding="utf-8")
    t0 = t
    t = re.sub(r'<script>/\*i18n-lazy\*/.*?</script>\n?', "", t, flags=re.S) if "i18n-lazy" in t else t
    achou = []
    def sub(m):
        nome = m.group(1).rsplit("/", 1)[-1]
        if nome in ("i18n-conteudo.js", "i18n-detalhes.js", "i18n-paginas.js"):
            return ""
        return f'<script defer src="{LOCAL.get(nome, m.group(1))}"></script>'
    t = re.sub(r'<script(?: defer)? src="([^"]+)"></script>', sub, t)
    if t != t0:
        f.write_text(t, encoding="utf-8")
print("defer e caminhos js/dados aplicados")

# Aplica uma CSP comum a páginas manuais e geradas; a política exige scripts locais ou origens explicitamente permitidas.
from security_policy import aplicar_csp
for f in PAGINAS_HTML:
    t = f.read_text(encoding="utf-8")
    protegido = aplicar_csp(t)
    if protegido != t:
        f.write_text(protegido, encoding="utf-8")
print("CSP aplicada em", len(PAGINAS_HTML), "páginas")


# Regenera a lista de arquivos do service worker e atualiza o cache quando o conteúdo muda.
from versao_cache import versao_cache
arqs = ["index.html", "offline.html", "style.css", "manifest.webmanifest", "dados/data.js", "dados/data-extra.js",
        "dados/data-mecanismos.js", "dados/revisoes.js", "dados/aprovacoes.js", "dados/revisao-pendente.js",
        "dados/medicamentos.js", "dados/data-farmaco-formas.js", "js/core.js", "js/i18n.js", "js/app.js", "js/ads.js",
        "icons/icon-192.png", "icons/logo.svg"]
sw = (raiz / "sw.js").read_text(encoding="utf-8-sig")
sw = re.sub(r'const BASE = \[.*?\];', lambda m: "const BASE = " + __import__("json").dumps(arqs) + ";", sw, flags=re.S)
versao = versao_cache(raiz, sw)
sw = re.sub(r'const VERSAO = "[^"]*";', lambda m: f'const VERSAO = "{versao}";', sw)
(raiz / "sw.js").write_text(sw, encoding="utf-8")
print(f"sw.js: shell essencial com {len(arqs)} arquivos; demais recursos entram no cache sob demanda")

# Acompanhamento de crescimento: avisa quando algo passa do limite que o GitHub Pages e a navegação suportam bem.
def _mb(b):
    return b / 1048576
_tot = sum(f.stat().st_size for f in raiz.rglob("*") if f.is_file() and ".git" not in f.parts)
_med = (raiz / "dados" / "medicamentos.js").stat().st_size if (raiz / "dados" / "medicamentos.js").exists() else 0
print(f"Tamanho do site: {_mb(_tot):.0f} MB (limite do Pages: 1024 MB) | dados/medicamentos.js: {_mb(_med):.2f} MB | fichas estaticas: {len(fichas)} | tempo de build: {time.time() - _inicio:.0f}s")
for _nome, _val, _lim in (("site", _mb(_tot), 700), ("medicamentos.js", _mb(_med), 2.0), ("fichas estaticas", len(fichas), 4000)):
    if _val > _lim:
        print(f"ATENCAO: {_nome} passou de {_lim} ({_val:.1f}); considere dividir os dados ou subir o corte de nomes comerciais (MIN_MARCAS_FICHA).")
