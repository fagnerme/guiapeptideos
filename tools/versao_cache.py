"""Identifica a versão do conteúdo publicado para atualização do cache offline."""
import hashlib
import pathlib
import re

EXTENSOES_TEXTO = {".html", ".css", ".js", ".json", ".xml", ".webmanifest", ".svg", ".txt"}


def versao_cache(raiz, service_worker):
    arquivos = [p for p in raiz.iterdir()
                if p.is_file() and (p.suffix in {".html", ".css", ".webmanifest"} or p.name == "ads.txt")]
    for nome in ("api", "cards", "comparar", "dados", "fichas", "icons", "js"):
        pasta = raiz / nome
        if pasta.exists():
            arquivos.extend(p for p in pasta.rglob("*") if p.is_file())
    digest = hashlib.sha256()
    for arquivo in sorted(arquivos, key=lambda p: p.relative_to(raiz).as_posix()):
        digest.update(arquivo.relative_to(raiz).as_posix().encode("utf-8"))
        digest.update(b"\0")
        conteudo = arquivo.read_bytes()
        if arquivo.suffix.lower() in EXTENSOES_TEXTO:
            conteudo = conteudo.replace(b"\r\n", b"\n")
        digest.update(conteudo)
        digest.update(b"\0")
    modelo = re.sub(r'const VERSAO = "[^"]*";', 'const VERSAO = "";', service_worker)
    digest.update(modelo.encode("utf-8"))
    return "guiapeptideos-" + digest.hexdigest()[:20]


def verificar(raiz):
    sw = (raiz / "sw.js").read_text(encoding="utf-8-sig")
    versoes = re.findall(r'const VERSAO = "([^"]+)";', sw)
    if len(versoes) != 1:
        raise ValueError("Não foi encontrada exatamente uma versão no service worker.")
    esperada = versao_cache(raiz, sw)
    if versoes[0] != esperada:
        raise ValueError(f"Cache desatualizado: {versoes[0]} != {esperada}. Execute o build.")
    return esperada


if __name__ == "__main__":
    try:
        print(f"Versão do cache verificada: {verificar(pathlib.Path(__file__).resolve().parent.parent)}")
    except (OSError, ValueError) as erro:
        raise SystemExit(str(erro))
