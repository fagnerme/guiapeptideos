"""Mescla tools/novos/novos_*.py no catalogo (idempotente). Uso: python tools\\mesclar_novos.py"""
import hashlib, json, re, runpy, sys, unicodedata
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOVOS = Path(__file__).resolve().parent / "novos"
MARC = NOVOS / "_mesclados.json"
CONFLITOS = NOVOS / "conflitos-identidade.json"
CATS = {"Hormônio", "Metabolismo", "Vitamina", "Suplemento e metabólito", "Longevidade", "Secretagogos de GH",
        "Imunomodulador", "Antimicrobiano", "Neuroproteção", "Gastrointestinal", "Mineral", "Cardiovascular",
        "Mitocondrial", "Nootrópico", "NAD e precursores", "Experimental", "Opioide", "Cosmético", "Antioxidante",
        "Mimético de exercício", "Muscular", "Sexual", "Antitumoral"}
FASES = {"Aprovado", "Fase 1", "Fase 2", "Fase 3", "Em investigação", "Não classificado", "Pré-clínico (animais)", "In vitro", "Descontinuado"}


def slug(n):
    s = unicodedata.normalize("NFD", n)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def js(x):
    return json.dumps(x, ensure_ascii=False)


def _caminho(nome):
    return RAIZ / ("js" if nome == "core.js" else "dados") / nome


def ler(nome):
    return _caminho(nome).read_bytes().decode("utf-8").replace("\r\n", "\n")


def gravar(nome, txt):
    _caminho(nome).write_bytes(txt.encode("utf-8"))


def termos_identidade(item, termo_en=None):
    """Termos de busca são indícios de conflito, não prova de sinonímia."""
    termos = [(item["nome"], "nome")]
    if termo_en:
        termos.append((termo_en, "termo_en"))
    forma = item.get("_forma") or {}
    if forma.get("original"):
        termos.append((forma["original"], "nome_da_forma"))
    for marca in item.get("_marcas") or item.get("marcas") or []:
        termos.append((marca, "marca"))
    for sinonimo in item.get("sinonimos") or []:
        termos.append((sinonimo, "sinonimo_na_fonte"))
    fontes = item.get("fontes") or []
    ids = set(re.findall(r"\bCHEMBL\d+\b", " ".join(fontes), re.I))
    if forma.get("chembl"):
        ids.add(forma["chembl"])
    if len(ids) == 1:
        termos.append((next(iter(ids)), "chembl"))
    return [(valor, origem) for valor, origem in termos if isinstance(valor, str) and slug(valor)]


def indexar_catalogo(peptideos, traducoes):
    indice = {}
    for item in peptideos:
        identificador = slug(item["nome"])
        for termo, origem in termos_identidade(item, traducoes.get(item["nome"])):
            indice.setdefault(slug(termo), {}).setdefault(identificador, {
                "id": identificador, "nome": item["nome"], "termos": []
            })["termos"].append({"termo": termo, "origem": origem})
    return indice


def conflitos_candidato(item, indice):
    conflitos = {}
    termos = termos_identidade(item, item.get("termo_en"))
    for termo, origem in termos:
        for identificador, registro in indice.get(slug(termo), {}).items():
            chave = (identificador, termo, origem)
            conflitos[chave] = {
                "termo_candidato": termo, "origem_candidato": origem,
                "registro": registro,
            }
    return list(conflitos.values())


def incluir_conflitos_lote(itens, limite):
    por_termo, chaves = {}, []
    for posicao, item in enumerate(itens):
        termos = {slug(termo) for termo, _ in termos_identidade(item, item.get("termo_en"))}
        chaves.append(termos)
        for termo in termos:
            por_termo.setdefault(termo, set()).add(posicao)
    selecionados = set(range(min(limite, len(itens))))
    fila = list(selecionados)
    while fila:
        for termo in chaves[fila.pop()]:
            for posicao in por_termo[termo] - selecionados:
                selecionados.add(posicao)
                fila.append(posicao)
    return [item for posicao, item in enumerate(itens) if posicao in selecionados]


def carregar_catalogo_atual():
    import gerar_fichas
    if (RAIZ / "_dump.html").exists():
        raise RuntimeError("Não é seguro gerar o catálogo: _dump.html já existe.")
    dados = gerar_fichas.despejar()
    if not dados or not isinstance(dados.get("P"), list) or not isinstance(dados.get("T"), dict):
        raise RuntimeError("Não foi possível gerar o catálogo atual para validação de identidade.")
    return dados


def auditar_catalogo(dados):
    indice = indexar_catalogo(dados["P"], dados["T"])
    grupos = [
        {"chave": chave, "registros": list(registros.values())}
        for chave, registros in sorted(indice.items()) if len(registros) > 1
    ]
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "origem": "Catálogo executado em navegador, incluindo medicamentos e formas relacionadas.",
        "registros_analisados": len(dados["P"]),
        "grupos_de_possivel_conflito": grupos,
        "limitacao": "Correspondência textual ou de identificador é um indício, não confirma equivalência. "
                     "Marcas podem identificar associações ou produtos diferentes. Não há classificação automática de evidências.",
    }


def planejar_consolidacao(dados, principal, outro, raiz):
    if not all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s) for s in (principal, outro)) or principal == outro:
        raise ValueError("Informe dois identificadores distintos e válidos.")
    registros = {}
    for identificador in (principal, outro):
        encontrados = [p for p in dados["P"] if slug(p["nome"]) == identificador]
        if len(encontrados) != 1:
            raise ValueError(f"Identificador {identificador!r} não corresponde a exatamente uma ficha.")
        registros[identificador] = encontrados[0]
    termos = {principal, outro, *(p["nome"].casefold() for p in registros.values())}
    referencias = []
    extensoes_texto = {".js", ".json", ".html", ".py", ".md", ".xml", ".yml", ".yaml", ".svg"}
    extensoes_binarias = {".png", ".jpg", ".jpeg", ".webp"}
    caminhos = [p for p in raiz.iterdir() if p.is_file()]
    for pasta in ("dados", "js", "tools", "fichas", "comparar", "api", "cards", ".github"):
        diretorio = raiz / pasta
        if diretorio.is_dir():
            caminhos.extend(p for p in diretorio.rglob("*") if p.is_file())
    for caminho in sorted(caminhos):
        if caminho.is_symlink() or "__pycache__" in caminho.parts or caminho.suffix.lower() not in extensoes_texto | extensoes_binarias:
            continue
        relativo = str(caminho.relative_to(raiz))
        nome_corresponde = any(t in relativo.casefold() for t in (principal, outro))
        if caminho.suffix.lower() in extensoes_binarias and not nome_corresponde:
            continue
        conteudo = caminho.read_bytes()
        termos_encontrados = []
        if caminho.suffix.lower() in extensoes_texto:
            texto = conteudo.decode("utf-8").casefold()
            termos_encontrados = sorted(t for t in termos if t in texto)
        if nome_corresponde or termos_encontrados:
            referencias.append({"arquivo": relativo, "sha256": hashlib.sha256(conteudo).hexdigest(),
                                "nome_corresponde": nome_corresponde, "termos": termos_encontrados})
    a, b = registros[principal], registros[outro]
    diferencas = [k for k in sorted(a.keys() | b.keys()) if k not in a or k not in b or a[k] != b[k]]
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "principal_proposto": principal, "outro": outro,
        "registros": registros, "campos_diferentes": diferencas,
        "arquivos_com_indicios": referencias,
        "limitacoes": [
            "Somente diagnóstico: nenhuma equivalência foi confirmada e nenhuma ficha foi alterada.",
            "A busca textual e por nome de arquivo pode omitir referências indiretas, sinônimos, arquivos binários e dados externos.",
            "Os hashes não são cópias de segurança; dados locais dos usuários e versões anteriores não foram capturados.",
            "A consolidação e a reversão ainda exigem planejamento e validação humana.",
        ],
    }


def registrar_conflitos(conflitos):
    CONFLITOS.write_text(json.dumps({
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "aviso": "Candidatos preservados; correspondências não confirmam equivalência.",
        "candidatos": conflitos,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    if "--planejar-consolidacao" in sys.argv:
        if len(sys.argv) != 5 or sys.argv[1] != "--planejar-consolidacao":
            raise SystemExit("Uso: --planejar-consolidacao SLUG_PRINCIPAL SLUG_OUTRO RELATORIO.json")
        principal, outro, destino = sys.argv[2:]
        resultado = planejar_consolidacao(carregar_catalogo_atual(), principal, outro, RAIZ)
        with Path(destino).open("x", encoding="utf-8") as arquivo:
            json.dump(resultado, arquivo, ensure_ascii=False, indent=2)
            arquivo.write("\n")
        print("Diagnóstico criado; nenhuma ficha foi alterada. Arquivos com indícios:", len(resultado["arquivos_com_indicios"]))
        return
    if "--auditar" in sys.argv:
        pos = sys.argv.index("--auditar")
        if len(sys.argv) <= pos + 1:
            raise SystemExit("Informe o caminho do relatório após --auditar.")
        resultado = auditar_catalogo(carregar_catalogo_atual())
        Path(sys.argv[pos + 1]).write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("registros analisados:", resultado["registros_analisados"],
              "| grupos de possíveis conflitos:", len(resultado["grupos_de_possivel_conflito"]))
        return
    feitos = set(json.loads(MARC.read_text("utf-8"))) if MARC.exists() else set()
    itens, por_slug = [], {}
    for f in sorted(NOVOS.glob("novos_*.py")):
        lista = runpy.run_path(str(f))["NOVOS"]
        for it in lista:
            s = slug(it["nome"])
            if s in feitos:
                continue
            itens.append((s, it))
            por_slug.setdefault(s, []).append((f.name, it))
    data = ler("data.js")
    existentes = {slug(m) for m in re.findall(r'P\("([^"]+)"', data)}
    existentes |= {slug(m) for m in re.findall(r'nome:\s*"([^"]+)"', data)}
    if not itens:
        if CONFLITOS.exists():
            registrar_conflitos([])
        print("nada a mesclar"); return
    dados_atuais = carregar_catalogo_atual()
    indice = indexar_catalogo(dados_atuais["P"], dados_atuais["T"])
    indice_lote = {}
    for _, it in itens:
        for chave, registros in indexar_catalogo([it], {it["nome"]: it.get("termo_en")}).items():
            indice_lote.setdefault(chave, {}).update(registros)
    mecs = ler("data-mecanismos.js")
    alvos = ler("data-alvos.js")
    ids_fam = set(re.findall(r'id:\s*"([^"]+)"', mecs))
    chaves_alvo = set(re.findall(r'^\s*([a-z0-9_]+):\s*\{\s*nome', alvos, re.M))
    novos, conflitos = [], []
    for s, it in itens:
        if len(por_slug[s]) > 1:
            conflitos.append({
                "nome": it["nome"],
                "conflitos": [
                    {"termo_candidato": it["nome"], "origem_candidato": "nome",
                     "registro": {"id": s, "nome": outro["nome"], "arquivo": arquivo}}
                    for arquivo, outro in por_slug[s]
                ],
            })
            continue
        achados_lote = [
            c for c in conflitos_candidato(it, indice_lote)
            if c["registro"]["id"] != s
        ]
        if achados_lote:
            conflitos.append({"nome": it["nome"], "conflitos": achados_lote})
            continue
        if s in existentes:
            conflitos.append({"nome": it["nome"], "conflitos": conflitos_candidato(it, indice)})
            continue
        if it.get("categoria") not in CATS:
            print("categoria invalida", it["nome"], it.get("categoria")); continue
        if it.get("fase") not in FASES:
            print("fase invalida", it["nome"], it.get("fase")); continue
        if it.get("familia") not in ids_fam:
            print("familia invalida", it["nome"], it.get("familia")); continue
        achados = conflitos_candidato(it, indice)
        if achados:
            conflitos.append({"nome": it["nome"], "conflitos": achados})
            continue
        novos.append((s, it))
        indice_novo = indexar_catalogo([it], {it["nome"]: it.get("termo_en")})
        for chave, registros in indice_novo.items():
            indice.setdefault(chave, {}).update(registros)
    registrar_conflitos(conflitos)
    if conflitos:
        print("PENDENTES: possíveis conflitos de identidade; candidatos preservados para validação:")
        for conflito in conflitos:
            print("  %s: %s" % (conflito["nome"], ", ".join(sorted({
                c["registro"]["nome"] for c in conflito["conflitos"]
            }))))
    if not novos:
        print("nada a mesclar"); return
    ps, extra, det, vias, farm, tl, ten, alv = [], [], [], [], [], [], [], []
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
        for a in it.get("alvos", []):
            if a in chaves_alvo:
                alv.append('if (ALVOS[%s]) ALVOS[%s].peps.push(%s);' % (js(a), js(a), js(s)))
        # familia
        m = re.search(r'id:\s*"%s".*?peptideos:\s*\[' % re.escape(it["familia"]), mecs, re.S)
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
    gravar("data-extra.js", xt.replace(ant, bloco_extra + ant, 1) if ant in xt else xt + bloco_extra)
    gravar("data-detalhes.js", ler("data-detalhes.js") + "\nObject.assign(DETALHES, {\n" + "\n".join(det) + "\n});\n")
    gravar("data-vias.js", ler("data-vias.js") + "\nObject.assign(VIAS, {\n" + "\n".join(vias) + "\n});\n")
    gravar("data-farmaco.js", ler("data-farmaco.js") + "\nObject.assign(FARMACO, {\n" + "\n".join(farm) + "\n});\n")
    gravar("data-timeline.js", ler("data-timeline.js") + "\nObject.assign(TIMELINE, {\n" + "\n".join(tl) + "\n});\n")
    gravar("data-alvos.js", alvos + "\n" + "\n".join(alv) + "\n")
    gravar("core.js", ler("core.js") + "\nObject.assign(TERMO_EN, {" + ", ".join(ten) + "});\n")
    feitos |= {s for s, _ in novos}
    for var, ok in (("AUTO_DADOS", lambda a: a is True), ("DSLD_DADOS", lambda a: a == "dsld")):
        autos = [s for s, it in novos if ok(it.get("auto"))]
        if autos:
            gravar("data-extra.js", ler("data-extra.js") + "\nvar %s = (typeof %s !== \"undefined\" ? %s : []).concat(" % (var, var, var) + js(autos) + ");\n")
    MARC.write_text(json.dumps(sorted(feitos)), "utf-8")
    print("mesclados:", len(novos))
    print("slugs:", " ".join(s for s, _ in novos))


if __name__ == "__main__":
    main()
