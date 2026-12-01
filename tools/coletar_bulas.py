"""Coleta, na bula oficial do DailyMed (NIH, dominio publico), os trechos de contraindicacoes, interacoes
medicamentosas e alerta de caixa preta, traduz para portugues e grava em dados/bulas/<slug>.json.
Uso: python tools\\coletar_bulas.py [--so SLUG ...] [--limite N]"""
import json, pathlib, re, sys, threading, time
import urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import atualizar as A
import coletar_estudos as E

raiz = pathlib.Path(__file__).resolve().parent.parent
PASTA = raiz / "dados" / "bulas"
API = "https://dailymed.nlm.nih.gov/dailymed/services/v2/"
NS = {"h": "urn:hl7-org:v3"}
SECOES = {"interacoes": "34073-7", "contraindicacoes": "34070-3", "caixa": "34066-1"}
LIMITE = 1400
REEMB = re.compile(r"\b(repackag|a-s medication|bryant ranch|proficient rx|direct[_ ]rx|nucare|quality care|preferred pharm|henry schein|medsource|rebel distributors|physicians total|remedyrepack|asclemed|enovachem)", re.I)
TRAVA_DAILYMED = threading.Lock()
LIMITE_EXCEDIDO = threading.Event()


def espera_limite(erro, tentativa):
    espera = 30 * (2 ** tentativa)
    valor = erro.headers.get("Retry-After") if erro.headers else None
    if valor:
        try:
            segundos = int(valor)
        except ValueError:
            try:
                data = parsedate_to_datetime(valor)
                if data.tzinfo is None:
                    data = data.replace(tzinfo=timezone.utc)
                segundos = data.timestamp() - time.time()
            except (TypeError, ValueError, OverflowError):
                segundos = 0
        espera = max(espera, segundos)
    return espera


def baixar(url):
    with TRAVA_DAILYMED:
        if LIMITE_EXCEDIDO.is_set():
            raise RuntimeError("Coleta DailyMed interrompida após limite persistente.")
        for tent in range(3):
            time.sleep(1)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "guia-peptideos (educativo)"})
                with urllib.request.urlopen(req, timeout=45) as r:
                    return r.read()
            except (urllib.error.URLError, OSError) as erro:
                if tent == 2:
                    if isinstance(erro, urllib.error.HTTPError) and erro.code == 429:
                        LIMITE_EXCEDIDO.set()
                    raise
                espera = espera_limite(erro, tent) if isinstance(erro, urllib.error.HTTPError) and erro.code == 429 else 1 + tent
                print(f"Falha ao consultar DailyMed, nova tentativa em {espera:.0f}s: {erro}", flush=True)
                time.sleep(espera)


def limpar(txt):
    txt = re.sub(r"\s+", " ", txt).strip()
    txt = re.sub(r"(\s\d+(\.\d+)+)+\s*$", "", txt)
    return re.sub(r"^\d+(\.\d+)*\s+", "", txt)


def cortar(txt, limite=LIMITE):
    """Corta em fim de frase para nao passar do limite; devolve (texto, foi_cortado)."""
    if len(txt) <= limite:
        return txt, False
    corte = txt[:limite]
    i = max(corte.rfind(". "), corte.rfind("; "))
    return (corte[:i + 1] if i > limite * 0.5 else corte.rstrip() + "…"), True


def secoes_do_xml(xml):
    raiz_xml = ET.fromstring(xml)
    achadas = {}
    for sec in raiz_xml.iter("{urn:hl7-org:v3}section"):
        c = sec.find("h:code", NS)
        if c is None:
            continue
        for chave, cod in SECOES.items():
            if c.get("code") == cod and chave not in achadas:
                txt = limpar(" ".join(sec.itertext()))
                titulo = sec.find("h:title", NS)
                if titulo is not None:
                    t = limpar("".join(titulo.itertext()))
                    if txt.lower().startswith(t.lower()):
                        txt = limpar(txt[len(t):])
                if len(txt) > 30:
                    achadas[chave] = txt
    return raiz_xml, achadas


def candidatos(termo):
    d = baixar(API + "spls.json?pagesize=8&drug_name=" + urllib.parse.quote(termo))
    resposta = json.loads(d)
    if not isinstance(resposta, dict) or not isinstance(resposta.get("data"), list):
        raise ValueError("Resposta DailyMed sem lista de bulas")
    lista = resposta["data"]
    return sorted(lista, key=lambda x: bool(REEMB.search(x.get("title", ""))))


def para_pt_longo(txt):
    partes, atual = [], ""
    for frase in re.split(r"(?<=[.;:])\s+", txt):
        if len(atual) + len(frase) > 700 and atual:
            partes.append(atual)
            atual = ""
        atual += (" " if atual else "") + frase
    if atual:
        partes.append(atual)
    out = [E.para_pt(p) for p in partes]
    return " ".join(out) if all(out) else ""


VIAS_PT = {"ORAL": "Oral", "SUBCUTANEOUS": "Subcutânea", "INTRAVENOUS": "Intravenosa", "INTRAMUSCULAR": "Intramuscular",
           "TOPICAL": "Tópica", "NASAL": "Nasal", "TRANSDERMAL": "Transdérmica", "SUBLINGUAL": "Sublingual", "INTRADERMAL": "Intradérmica",
           "OPHTHALMIC": "Oftálmica", "INTRATHECAL": "Intratecal", "RECTAL": "Retal", "VAGINAL": "Vaginal", "INHALATION": "Inalatória",
           "RESPIRATORY (INHALATION)": "Inalatória", "INTRAVITREAL": "Intravítrea", "BUCCAL": "Bucal", "INTRA-ARTICULAR": "Intra-articular"}


def vias_do_xml(xml):
    return sorted({VIAS_PT.get((e.get("displayName") or "").upper(), (e.get("displayName") or "").capitalize())
                   for e in ET.fromstring(xml).iter("{urn:hl7-org:v3}routeCode") if e.get("displayName")})


def coletar_item(nome, termo):
    achados = []
    for c in candidatos(termo)[:8]:
        xml = baixar(API + "spls/%s.xml" % c["setid"])
        _, sec = secoes_do_xml(xml)
        vias = vias_do_xml(xml)
        if sec and vias:
            achados.append((bool(REEMB.search(c.get("title", ""))), len(vias), c, sec, vias))
    achados.sort(key=lambda a: (a[0], a[1]))
    cobertas, bulas = set(), []
    for _, _, c, sec, vias in achados:
        if set(vias) <= cobertas or len(bulas) >= 4:
            continue
        cobertas |= set(vias)
        b = {"via": " + ".join(vias), "setid": c["setid"], "titulo": c["title"], "publicado": c.get("published_date"), "secoes": {}}
        for chave, txt in sec.items():
            en, cortado = cortar(txt)
            b["secoes"][chave] = {"en": en, "pt": para_pt_longo(en), "cortado": cortado}
        bulas.append(b)
    if not bulas:
        return None
    return {
        "fonte": "DailyMed (NIH/NLM)",
        "coletadaEm": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bulas": bulas,
    }


def medicamentos_promovidos(ja, limite):
    """Medicamentos com ficha estática (5+ nomes comerciais, mesma regra de js/core.js) que ainda não têm bula coletada; poucos por rodada."""
    arq = raiz / "dados" / "medicamentos.js"
    if not arq.exists():
        return []
    t = arq.read_text(encoding="utf-8")
    itens = json.loads(t[t.index("{"):t.rindex("}") + 1])["itens"]
    novos = [(i["n"], "Aprovado", i["n"]) for i in itens if not i.get("f") and not i.get("r") and len(i.get("m") or []) >= 5 and A.slug(i["n"]) not in ja]
    return novos[:limite]


def main():
    LIMITE_EXCEDIDO.clear()
    args = sys.argv[1:]
    so = set(args[args.index("--so") + 1:]) if "--so" in args else set()
    limite = int(args[args.index("--limite") + 1]) if "--limite" in args else 0
    novos_med = int(args[args.index("--novos") + 1]) if "--novos" in args else 40
    cat = [c for c in A.catalogo() if c[1] == "Aprovado" or so]
    PASTA.mkdir(exist_ok=True)
    idx_path = PASTA / "index.json"
    idx = set(json.loads(idx_path.read_text(encoding="utf-8"))) if idx_path.exists() else set()
    sem_path = PASTA / "sem-bula.json"  # medicamentos sem bula no DailyMed: não são tentados de novo a cada rodada
    sem = set(json.loads(sem_path.read_text(encoding="utf-8"))) if sem_path.exists() else set()
    cat_base = {A.slug(c[0]) for c in cat}
    meds = medicamentos_promovidos(idx | sem | cat_base, 100000 if so else novos_med)
    cat += meds
    if "--so-med" in args:
        cat = meds
    meds_slugs = {A.slug(c[0]) for c in meds}
    if so:
        cat = [c for c in cat if A.slug(c[0]) in so]
    if limite:
        cat = cat[:limite]

    def trabalho(c):
        try:
            return A.slug(c[0]), coletar_item(c[0], c[2])
        except Exception as ex:
            return A.slug(c[0]), ex

    feitos = falhas = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for s, r in ex.map(trabalho, cat):
            feitos += 1
            f = PASTA / (s + ".json")
            if isinstance(r, Exception):
                print("erro", s, r)
                if LIMITE_EXCEDIDO.is_set():
                    raise RuntimeError("Limite DailyMed persistente; coleta interrompida e índices não atualizados.") from r
                falhas += 1
            elif r:
                f.write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                idx.add(s)
            elif s in meds_slugs:
                sem.add(s)
            if feitos % 25 == 0:
                print(feitos, "/", len(cat), flush=True)
    if falhas:
        raise RuntimeError(f"Falha na coleta de {falhas} bula(s); índices não atualizados.")
    idx_path.write_text(json.dumps(sorted(idx), separators=(",", ":")), encoding="utf-8")
    sem_path.write_text(json.dumps(sorted(sem), separators=(",", ":")), encoding="utf-8")
    E.salvar_cache()
    print("itens com bula:", len(idx))


if __name__ == "__main__":
    main()
