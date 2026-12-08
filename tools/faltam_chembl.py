"""Cruza o ChEMBL (peptideos/proteinas em fase clinica) com o catalogo e lista o que falta.
Uso: python tools\\faltam_chembl.py   -> grava tools\\novos\\_chembl_faltam.json"""
import json, re, time, unicodedata, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "novos" / "_chembl_faltam.json"
CONFLITOS = Path(__file__).resolve().parent / "novos" / "conflitos-chaves-chembl.json"
API = "https://www.ebi.ac.uk/chembl/api/data/"


def get(u):
    for _ in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=60) as r:
                return json.load(r)
        except Exception:
            time.sleep(3)
    return {}


def norm(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"\(.*?\)", " ", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def stem(s):
    s = norm(s)
    return re.sub(r"(ide|ida|ina|ine|in|e|a|o)$", "", s)


SAIS = re.compile(r"\b(acetate|hydrochloride|sulfate|sulphate|mesylate|pamoate|trifluoroacetate|sodium|diethylamine|zinc|tannate|trifutate|trifluate|anhydrous|hcl|human|synthetic|porcine|ovine|alfa|alpha|beta)\b", re.I)


def base(nome):
    return re.sub(r"\s+", " ", SAIS.sub(" ", nome)).strip()


def chaves_catalogo():
    ch = set()
    txt = ""
    for f in (RAIZ / "dados").glob("data*.js"):
        txt += f.read_bytes().decode("utf-8", "ignore")
    txt += (RAIZ / "js" / "core.js").read_bytes().decode("utf-8", "ignore")
    for f in (Path(__file__).resolve().parent / "novos").glob("novos_*.py"):
        txt += f.read_bytes().decode("utf-8", "ignore")
    for m in re.findall(r'P\("([^"]+)"', txt):
        for parte in re.split(r"\s*/\s*", m):
            ch.add(stem(parte))
    for m in re.findall(r'"([^"]+)":\s*"([^"]+)"', txt):
        for parte in re.split(r"\s*/\s*", m[0]) + re.split(r"\s*/\s*", m[1]):
            if len(parte) < 60:
                ch.add(stem(parte))
    for m in re.findall(r'"(?:nome|termo_en)":\s*"([^"]+)"', txt):
        for parte in re.split(r"\s*/\s*", m):
            ch.add(stem(parte))
    return ch


def main():
    cat = chaves_catalogo()
    faltam, conflitos, total, vistos = [], [], 0, set()
    for tipo in ("Protein",):  # moleculas pequenas (hormonios/suplementos) ficam com a lista curada
        off = 0
        while True:
            d = get(API + "molecule.json?max_phase__gte=1&molecule_type=%s&limit=200&offset=%d" % (tipo, off))
            if (not isinstance(d, dict) or not isinstance(d.get("molecules"), list)
                    or not isinstance(d.get("page_meta"), dict) or "next" not in d["page_meta"]):
                raise RuntimeError(f"Consulta ChEMBL incompleta no deslocamento {off}; relatórios anteriores preservados")
            for m in d["molecules"]:
                total += 1
                nome = (m.get("pref_name") or "").strip()
                if not nome or re.search(r"(technetium|indium|gallium|lutetium|copper|yttrium|iodine|\bI ?1[23]\d|oxodotreotide|pentetreotide|vipivotide|mertiatide|apcitide|depreotide)", nome, re.I):
                    continue
                identificador = m.get("molecule_chembl_id")
                if not isinstance(identificador, str) or not re.fullmatch(r"CHEMBL\d+", identificador) or identificador in vistos:
                    raise ValueError(f"Identificador ChEMBL inválido ou duplicado: {identificador!r}")
                vistos.add(identificador)
                sins = [s["molecule_synonym"] for s in (m.get("molecule_synonyms") or [])]
                termos = [x for x in [nome] + sins if x and stem(base(x)) in cat]
                if termos:
                    conflitos.append({"nome": nome, "chembl": identificador, "termos": termos, "sinonimos": sins})
                    continue
                seq = ""
                for bc in (m.get("biotherapeutic") or {}).get("biocomponents") or []:
                    seq = bc.get("sequence") or seq
                faltam.append({"nome": nome, "chembl": identificador, "fase": m.get("max_phase"),
                               "aprov": m.get("first_approval"), "seq": seq, "tam": len(seq),
                               "sinonimos": sins})
            if not d["page_meta"]["next"]:
                break
            off += 200
    OUT.write_text(json.dumps(faltam, ensure_ascii=False, indent=1), "utf-8")
    CONFLITOS.write_text(json.dumps({
        "aviso": "Correspondências normalizadas são indícios, não demonstram equivalência entre formas.",
        "candidatos": conflitos,
    }, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("analisados:", total, "faltam:", len(faltam), "correspondências pendentes:", len(conflitos))


if __name__ == "__main__":
    main()
