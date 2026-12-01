import base64
import hashlib
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit


INLINE_BOOTSTRAP_PERMITIDO = '''const swOffline = navigator.serviceWorker?.controller?.scriptURL;
if (swOffline) document.getElementById("offline-catalogo").href = new URL("index.html", swOffline).href;'''

POLITICA_CSP = "; ".join((
    "default-src 'self'",
    "base-uri 'self'",
    "object-src 'none'",
    "form-action 'self'",
    "script-src 'self' https://*.google.com https://*.googleapis.com https://*.googlesyndication.com",
    "script-src-attr 'none'",
    "style-src 'self' 'unsafe-inline' https://*.google.com https://*.googleapis.com https://*.gstatic.com",
    "img-src 'self' data: blob: https://*.google.com https://*.googleusercontent.com https://*.gstatic.com https://*.googlesyndication.com https://*.doubleclick.net",
    "font-src 'self' data: https://*.gstatic.com",
    "connect-src 'self' https://clinicaltrials.gov https://eutils.ncbi.nlm.nih.gov https://api.fda.gov https://*.google.com https://*.googleapis.com https://*.googlesyndication.com https://*.doubleclick.net",
    "frame-src 'self' https://*.google.com https://*.googlesyndication.com https://*.doubleclick.net",
    "worker-src 'self'",
    "manifest-src 'self'",
    "media-src 'self' blob:",
    "upgrade-insecure-requests",
))


class _InlineScriptCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inline_scripts = []
        self.inline_handler = False
        self._coletar_script = False
        self._conteudo_script = []
        self.push_api_urls = []

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        if tag.lower() == "meta" and (atributos.get("name") or "").lower() == "push-api":
            self.push_api_urls.append((atributos.get("content") or "").strip())
        if tag.lower() == "script" and "src" not in atributos:
            tipo = (atributos.get("type") or "").lower().split(";", 1)[0].strip()
            self._coletar_script = tipo not in ("application/json", "application/ld+json")
            self._conteudo_script = []
        self.inline_handler |= any(nome.lower().startswith("on") for nome, _ in attrs)

    def handle_data(self, data):
        if self._coletar_script:
            self._conteudo_script.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._coletar_script:
            self.inline_scripts.append("".join(self._conteudo_script))
            self._coletar_script = False
            self._conteudo_script = []


def aplicar_csp(conteudo):
    parser = _InlineScriptCheck()
    parser.feed(conteudo)
    if len(parser.push_api_urls) > 1:
        raise ValueError("Configure somente uma origem para o Worker de notificações.")
    push_origem = ""
    if parser.push_api_urls and parser.push_api_urls[0]:
        try:
            url = urlsplit(parser.push_api_urls[0])
            if (url.scheme != "https" or not url.hostname or url.username or url.password
                    or url.path not in ("", "/") or url.query or url.fragment):
                raise ValueError
            push_origem = f" https://{url.netloc}"
        except ValueError:
            raise ValueError("A origem do Worker de notificações deve ser uma URL HTTPS sem caminho.") from None

    hashes = []
    for codigo in parser.inline_scripts:
        if codigo.strip() != INLINE_BOOTSTRAP_PERMITIDO:
            raise ValueError("Script inline não autorizado; mova-o para um arquivo local.")
        digest = base64.b64encode(hashlib.sha256(codigo.encode("utf-8")).digest()).decode("ascii")
        hashes.append("'sha256-" + digest + "'")
    if parser.inline_handler:
        raise ValueError("Manipulador de evento inline encontrado; use addEventListener.")

    politica = POLITICA_CSP.replace(
        "script-src 'self'",
        "script-src 'self'" + ((" " + " ".join(hashes)) if hashes else ""),
    ).replace("connect-src 'self'", "connect-src 'self'" + push_origem)
    meta = '<meta http-equiv="Content-Security-Policy" content="{}">'.format(
        html.escape(politica, quote=True)
    )
    padrao = re.compile(
        r'<meta\s+http-equiv=["\']Content-Security-Policy["\'][^>]*>',
        re.IGNORECASE,
    )
    if padrao.search(conteudo):
        return padrao.sub(meta, conteudo, count=1)
    if "</head>" not in conteudo.lower():
        raise ValueError("Documento HTML sem </head>; não foi possível aplicar CSP.")
    indice = conteudo.lower().index("</head>")
    return conteudo[:indice] + meta + "\n" + conteudo[indice:]
