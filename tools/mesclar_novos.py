"""Mescla tools/novos/novos_*.py no catalogo (idempotente). Uso: python tools\\mesclar_novos.py"""
import json, re, runpy, sys, unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOVOS = Path(__file__).resolve().parent / "novos"
MARC = NOVOS / "_mesclados.json"
CATS = {"Hormônio", "Metabolismo", "Vitamina", "Suplemento e metabólito", "Longevidade", "Secretagogos de GH",
        "Imunomodulador", "Antimicrobiano", "Neuroproteção", "Gastrointestinal", "Mineral", "Cardiovascular",
        "Mitocondrial", "Nootrópico", "NAD e precursores", "Experimental", "Opioide", "Cosmético", "Antioxidante",
        "Mimético de exercício", "Muscular", "Sexual", "Antitumoral"}
FASES = {"Aprovado", "Fase 1", "Fase 2", "Fase 3", "Em investigação", "Pré-clínico (animais)", "In vitro", "Descontinuado"}


def slug(n):
    s = unicodedata.normalize("NFD", n)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def identidade(n):
    return slug(n).replace("-", "")


def nomes_item(it):
    return [it["nome"], *(it.get("sinonimos") or []), it.get("termo_en") or ""]


def js(x):
    return json.dumps(x, ensure_ascii=False)


def _caminho(nome):
    return RAIZ / ("js" if nome == "core.js" else "dados") / nome


def ler(nome):
    return _caminho(nome).read_bytes().decode("utf-8").replace("\r\n", "\n")


def gravar(nome, txt):
    _caminho(nome).write_bytes(txt.encode("utf-8"))


def main():
    feitos = set(json.loads(MARC.read_text("utf-8"))) if MARC.exists() else set()
    itens, vistos = [], set()
    for f in sorted(NOVOS.glob("novos_*.py")):
        try:
            lista = runpy.run_path(str(f))["NOVOS"]
        except Exception as e:
            print("ERRO ao importar", f.name, e)
            continue
        for it in lista:
            s = slug(it["nome"])
            if s in feitos or s in vistos:
                continue
            vistos.add(s)
            itens.append((s, it))
    data = ler("data.js")
    existentes = {identidade(m) for m in re.findall(r'P\("([^"]+)"', data)}
    existentes |= {identidade(m) for m in re.findall(r'nome:\s*"([^"]+)"', data)}
    for bloco in re.findall(r"Object\.assign\(SINONIMOS_AUTO,\s*(\{[^\n]*\})\);", ler("data-extra.js")):
        existentes.update(identidade(nome) for aliases in json.loads(bloco).values() for nome in aliases)
    core = ler("core.js")
    termos = re.search(r"const TERMO_EN = \{(.*?)\n\};", core, re.S)
    if termos:
        existentes.update(identidade(valor) for _, valor in re.findall(r'"([^"]+)":\s*"([^"]+)"', termos.group(1)))
    for bloco in re.findall(r"Object\.assign\(TERMO_EN,\s*(\{[^\n]*\})\);", core):
        existentes.update(identidade(valor) for valor in json.loads(bloco).values())
    mecs = ler("data-mecanismos.js")
    alvos = ler("data-alvos.js")
    ids_fam = set(re.findall(r'id:\s*"([^"]+)"', mecs))
    chaves_alvo = set(re.findall(r'^\s*([a-z0-9_]+):\s*\{\s*nome', alvos, re.M))
    novos = []
    for s, it in itens:
        chaves = {identidade(n) for n in nomes_item(it) if n}
        if chaves & existentes:
            print("pulado (nome ou sinonimo ja existe):", it["nome"])
            continue
        if it.get("categoria") not in CATS:
            print("categoria invalida", it["nome"], it.get("categoria")); continue
        if it.get("fase") not in FASES:
            print("fase invalida", it["nome"], it.get("fase")); continue
        if it.get("familia") not in ids_fam and not (it.get("auto") in {"ctgov", "chembl_lab", "chembl_animais"} and it.get("familia") is None):
            print("familia invalida", it["nome"], it.get("familia")); continue
        if it.get("tipo") and it["tipo"] not in {"desconhecido"}:
            print("tipo invalido", it["nome"], it["tipo"]); continue
        novos.append((s, it))
        existentes.update(chaves)
    if not novos:
        print("nada a mesclar"); return
    ps, extra, det, vias, farm, tl, ten, alv, sinonimos, tipos = [], [], [], [], [], [], [], [], {}, {}
    for s, it in novos:
        ps.append("P(%s, %s, %s, %s, %s, %s, %s, %s);" % tuple(js(it[k]) for k in (
            "nome", "categoria", "fase", "status", "mecanismo", "evidencia", "riscos", "fontes")))
        extra.append("  %s: [%s, %s]," % (js(it["nome"]), js(it["oque"]), js(it["beneficios"])))
        d = it["det"]
        det.append("  %s: %s," % (js(s), js({k: d[k] for k in ("oque", "age", "hist", "estudos", "evitar")})))
        if it.get("vias"):
            vias.append("  %s: %s," % (js(s), js(it["vias"])))
        f = it.get("farmaco")
        if f:
            farm.append("  %s: %s," % (js(s), js({"h": f.get("h"), "txt": f.get("txt", ""), "arm": f.get("arm", "")})))
        if it.get("timeline"):
            tl.append("  %s: %s," % (js(it["nome"]), js(it["timeline"])))
        if it.get("termo_en"):
            ten.append("%s: %s" % (js(it["nome"]), js(it["termo_en"])))
        if it.get("sinonimos"):
            sinonimos[s] = it["sinonimos"]
        if it.get("tipo"):
            tipos[it["nome"]] = it["tipo"]
        for a in it.get("alvos", []):
            if a in chaves_alvo:
                alv.append('if (ALVOS[%s]) ALVOS[%s].peps.push(%s);' % (js(a), js(a), js(s)))
        # familia
        m = re.search(r'id:\s*"%s".*?peptideos:\s*\[' % re.escape(it["familia"]), mecs, re.S) if it.get("familia") else None
        if m:
            i, instr = m.end(), False
            while True:
                c = mecs[i]
                if instr:
                    if c == "\\":
                        i += 1
                    elif c == '"':
                        instr = False
                elif c == '"':
                    instr = True
                elif c == "]":
                    break
                i += 1
            vazio = mecs[m.end():i].strip() == ""
            mecs = mecs[:i] + ("" if vazio else ", ") + js(it["nome"]) + mecs[i:]
    marc = "\nP_NOVOS_ANCORA"
    # data.js: apos a ultima chamada P(
    ult = [m for m in re.finditer(r'^P\(.*$', data, re.M)][-1]
    data = data[:ult.end()] + "\n" + "\n".join(ps) + data[ult.end():]
    gravar("data.js", data)
    gravar("data-mecanismos.js", mecs)
    ant = "\nPEPTIDES.forEach(p => {\n  const e = EXTRA[p.nome];"
    xt = ler("data-extra.js")
    bloco_extra = "\nObject.assign(EXTRA, {\n" + "\n".join(extra) + "\n});\n"
    # o laço que aplica EXTRA às fichas deve rodar depois de todos os blocos
    xt = xt.replace(ant, bloco_extra + ant, 1) if ant in xt else xt + bloco_extra
    if sinonimos:
        xt += "\nObject.assign(SINONIMOS_AUTO, " + js(sinonimos) + ");\n"
    gravar("data-extra.js", xt)
    gravar("data-detalhes.js", ler("data-detalhes.js") + "\nObject.assign(DETALHES, {\n" + "\n".join(det) + "\n});\n")
    if vias:
        gravar("data-vias.js", ler("data-vias.js") + "\nObject.assign(VIAS, {\n" + "\n".join(vias) + "\n});\n")
    if farm:
        gravar("data-farmaco.js", ler("data-farmaco.js") + "\nObject.assign(FARMACO, {\n" + "\n".join(farm) + "\n});\n")
    if tl:
        gravar("data-timeline.js", ler("data-timeline.js") + "\nObject.assign(TIMELINE, {\n" + "\n".join(tl) + "\n});\n")
    if alv:
        gravar("data-alvos.js", alvos + "\n" + "\n".join(alv) + "\n")
    gravar("core.js", ler("core.js") + "\nObject.assign(TERMO_EN, {" + ", ".join(ten) + "});\n")
    if tipos:
        gravar("core.js", ler("core.js") + "\nObject.assign(TIPO_POR_NOME, " + js(tipos) + ");\n")
    feitos |= {s for s, _ in novos}
    for var, ok in (("AUTO_DADOS", lambda a: a is True), ("DSLD_DADOS", lambda a: a == "dsld"),
                    ("CTG_DADOS", lambda a: a == "ctgov"), ("CHLAB_DADOS", lambda a: a == "chembl_lab"),
                    ("CHANIM_DADOS", lambda a: a == "chembl_animais")):
        autos = [s for s, it in novos if ok(it.get("auto"))]
        if autos:
            gravar("data-extra.js", ler("data-extra.js") + "\nvar %s = (typeof %s !== \"undefined\" ? %s : []).concat(" % (var, var, var) + js(autos) + ");\n")
    MARC.write_text(json.dumps(sorted(feitos)), "utf-8")
    print("mesclados:", len(novos))
    print("slugs:", " ".join(s for s, _ in novos))


if __name__ == "__main__":
    main()
