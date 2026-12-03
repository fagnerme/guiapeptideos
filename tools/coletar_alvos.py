"""Coleta os alvos biologicos de cada item: ChEMBL (mecanismo e alvo) + UniProt (funcao da proteina, CC BY 4.0),
traduz a funcao para portugues e grava em dados/alvos-bio/<slug>.json.
Uso: python tools\\coletar_alvos.py [--so SLUG ...] [--limite N] [--incremental]"""
import json, os, pathlib, re, sys, tempfile, threading, time
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import atualizar as A
import coletar_estudos as E

raiz = pathlib.Path(__file__).resolve().parent.parent
PASTA = raiz / "dados" / "alvos-bio"
CH = "https://www.ebi.ac.uk/chembl/api/data/"
UP = "https://rest.uniprot.org/uniprotkb/"
ACAO = {"AGONIST": "Ativa", "PARTIAL AGONIST": "Ativa parcialmente", "ANTAGONIST": "Bloqueia", "INHIBITOR": "Inibe",
        "MODULATOR": "Modula", "POSITIVE ALLOSTERIC MODULATOR": "Reforça", "BINDING AGENT": "Liga-se a", "SUBSTRATE": "Substrato de",
        "RELEASING AGENT": "Libera", "ACTIVATOR": "Ativa", "STIMULATOR": "Estimula", "OPENER": "Abre", "BLOCKER": "Bloqueia",
        "INVERSE AGONIST": "Agonista inverso de", "NEGATIVE ALLOSTERIC MODULATOR": "Reduz a ação de", "CROSS-LINKING AGENT": "Une"}
_trava = threading.Lock()
_uniprot = {}


def gravar_json(arquivo, dados):
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=arquivo.parent, prefix=".tmp-alvos-", delete=False) as f:
            temporario = pathlib.Path(f.name)
            json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(temporario, arquivo)
    finally:
        if temporario and temporario.exists():
            temporario.unlink()


def pedir(url):
    for tent in range(2):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "guia-peptideos (educativo)"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.load(r)
        except (urllib.error.URLError, OSError, ValueError) as erro:
            if tent == 1:
                raise RuntimeError(f"Falha ao consultar {urllib.parse.urlparse(url).hostname}: {erro}") from erro
            time.sleep(1)


def molecula(nome, termo):
    """Procura a molecula no ChEMBL pelos nomes do item (sinonimo exato)."""
    cand = []
    for n in (termo, re.sub(r"\s*\(.*?\)", "", nome), *re.findall(r"\(([^)]+)\)", nome)):
        for parte in re.split(r"\s*/\s*", n or ""):
            parte = parte.strip()
            if len(parte) > 3 and parte.lower() not in cand:
                cand.append(parte.lower())
    for c in cand[:4]:
        d = pedir(CH + "molecule.json?limit=2&molecule_synonyms__molecule_synonym__iexact=" + urllib.parse.quote(c))
        mols = d.get("molecules", [])
        if len(mols) == 1:
            return mols[0]["molecule_chembl_id"]
    return None


def limpar_funcao(t):
    t = re.sub(r"\s*\((?:PubMed|By similarity|Probable|Potential)[^)]*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 700:
        corte = t[:700]
        i = corte.rfind(". ")
        t = corte[:i + 1] if i > 300 else corte.rstrip() + "…"
    return t


def proteina(acc):
    with _trava:
        if acc in _uniprot:
            return _uniprot[acc]
    d = pedir(UP + acc + ".json?fields=gene_names,cc_function,protein_name")
    func = ""
    for c in d.get("comments", []):
        if c.get("commentType") == "FUNCTION" and c.get("texts"):
            func = limpar_funcao(c["texts"][0]["value"])
            break
    genes = d.get("genes") or []
    r = {"gene": (genes[0].get("geneName") or {}).get("value", "") if genes else "", "funcaoEn": func}
    with _trava:
        _uniprot[acc] = r
    return r


def coletar_item(nome, termo):
    mid = molecula(nome, termo)
    if not mid:
        return None
    mecs = pedir(CH + "mechanism.json?limit=10&molecule_chembl_id=" + mid).get("mechanisms", [])
    alvos, vistos = [], set()
    for m in mecs:
        tid = m.get("target_chembl_id")
        if not tid or tid in vistos:
            continue
        vistos.add(tid)
        t = pedir(CH + "target/%s.json" % tid)
        if not t:
            continue
        comps = t.get("target_components") or []
        acc = comps[0].get("accession") if comps else None
        info = proteina(acc) if acc and t.get("organism") == "Homo sapiens" else {"gene": "", "funcaoEn": ""}
        acao = (m.get("action_type") or "").upper()
        alvos.append({"nome": t.get("pref_name"), "organismo": t.get("organism"), "uniprot": acc if t.get("organism") == "Homo sapiens" else None,
                      "gene": info["gene"], "acao": ACAO.get(acao, ""), "mecanismoEn": m.get("mechanism_of_action") or "",
                      "funcaoEn": info["funcaoEn"]})
        if len(alvos) >= 3:
            break
    if not alvos:
        return None
    for a in alvos:
        a["nomePt"] = E.para_pt(a["nome"]) if a["nome"] else ""
        a["mecanismoPt"] = E.para_pt(a["mecanismoEn"])
        a["funcaoPt"] = " ".join(E.para_pt(p) for p in re.split(r"(?<=\.)\s+", a["funcaoEn"]) if p) if a["funcaoEn"] else ""
    return {"fontes": "ChEMBL (CC BY-SA 3.0) e UniProt (CC BY 4.0)", "chembl": mid, "alvos": alvos}


def main():
    args = sys.argv[1:]
    so = set(args[args.index("--so") + 1:]) if "--so" in args else set()
    limite = int(args[args.index("--limite") + 1]) if "--limite" in args else 0
    cat = A.catalogo_coletavel()
    if so:
        cat = [c for c in cat if A.slug(c[0]) in so]
    PASTA.mkdir(exist_ok=True)
    idx_path = PASTA / "index.json"
    idx = set(json.loads(idx_path.read_text(encoding="utf-8"))) if idx_path.exists() else set()
    estado_path = PASTA / "consultas.json"
    estado = json.loads(estado_path.read_text(encoding="utf-8")) if estado_path.exists() else {"itens": {}}
    if not isinstance(estado, dict) or not isinstance(estado.get("itens"), dict):
        raise ValueError("Estado das consultas de alvos inválido")
    if "--incremental" in args and not so:
        cat.sort(key=lambda c: estado["itens"].get(A.slug(c[0]), {}).get("tentadoEm", ""))
        if limite:
            falhados = [c for c in cat if estado["itens"].get(A.slug(c[0]), {}).get("situacao") == "falha"]
            outros = [c for c in cat if estado["itens"].get(A.slug(c[0]), {}).get("situacao") != "falha"]
            repeticoes = min(len(falhados), max(1, limite // 4))
            cat = falhados[:repeticoes] + outros + falhados[repeticoes:]
    if limite:
        cat = cat[:limite]

    def trabalho(c):
        try:
            return A.slug(c[0]), coletar_item(c[0], c[2])
        except Exception as ex:
            return A.slug(c[0]), ex

    feitos = falhas = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futuros = [ex.submit(trabalho, c) for c in cat]
        for futuro in as_completed(futuros):
            s, r = futuro.result()
            feitos += 1
            if isinstance(r, Exception):
                falhas += 1
                situacao = "falha"
                print("erro", s, r, flush=True)
            elif r:
                situacao = "encontrado"
                gravar_json(PASTA / (s + ".json"), r)
                idx.add(s)
            else:
                situacao = "sem_resultado"
            estado["itens"][s] = {"situacao": situacao, "tentadoEm": datetime.now(timezone.utc).isoformat()}
            gravar_json(idx_path, sorted(idx))
            gravar_json(estado_path, estado)
            if feitos % 10 == 0:
                print(feitos, "/", len(cat), flush=True)
    gravar_json(idx_path, sorted(idx))
    gravar_json(estado_path, estado)
    E.salvar_cache()
    print(f"Consultados: {feitos}; falhas: {falhas}; itens com alvos: {len(idx)}", flush=True)
    if falhas:
        print(f"::warning::Falha ao consultar {falhas} item(ns); dados anteriores foram preservados.", flush=True)


if __name__ == "__main__":
    main()
