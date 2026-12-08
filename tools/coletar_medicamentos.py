"""Coleta medicamentos aprovados (ChEMBL, fase 4) e liga o principio ativo aos nomes comerciais.
Fontes abertas: ChEMBL (nomes comerciais internacionais, ATC, vias, alertas) e dados abertos da Anvisa (marcas do Brasil).
Saidas:
  dados/medicamentos.js    indice leve (const MEDICAMENTOS), integrado ao catalogo em index, buscar e peptideo
  js/core.js               bloco MARCAS_AUTO (marcas das substancias que ja tem ficha no catalogo)
Formas reconhecidas são ligadas ao ativo-base somente por correspondência exata após normalização conservadora.
Uso: python tools/coletar_medicamentos.py [--sem-anvisa]"""
import csv, io, json, re, sys, time, unicodedata, urllib.error, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tools"))
import atualizar

API = "https://www.ebi.ac.uk/chembl/api/data/"
ANVISA = "https://dados.anvisa.gov.br/dados/CONSULTAS/PRODUTOS/TA_CONSULTA_MEDICAMENTOS.CSV"
INI, FIM = "/*marcas-auto:inicio*/", "/*marcas-auto:fim*/"

ATC1 = {"A": "Aparelho digestivo e metabolismo", "B": "Sangue e órgãos hematopoéticos", "C": "Cardiovascular", "D": "Dermatológicos",
        "G": "Geniturinário e hormônios sexuais", "H": "Hormônios sistêmicos", "J": "Anti-infecciosos de uso sistêmico",
        "L": "Antineoplásicos e imunomoduladores", "M": "Musculoesquelético", "N": "Sistema nervoso", "P": "Antiparasitários",
        "R": "Aparelho respiratório", "S": "Órgãos dos sentidos", "V": "Diversos"}
ATC2 = {"A01": "Estomatológicos", "A02": "Acidez e úlcera (antiácidos, IBPs)", "A03": "Distúrbios funcionais gastrointestinais", "A04": "Antieméticos",
        "A05": "Terapia biliar e hepática", "A06": "Laxantes", "A07": "Antidiarreicos e anti-inflamatórios intestinais", "A08": "Antiobesidade",
        "A09": "Digestivos e enzimas", "A10": "Antidiabéticos", "A11": "Vitaminas", "A12": "Minerais", "A14": "Anabolizantes", "A16": "Outros do trato digestivo e metabolismo",
        "B01": "Antitrombóticos", "B02": "Antihemorrágicos", "B03": "Antianêmicos", "B05": "Substitutos do sangue e soluções", "B06": "Outros hematológicos",
        "C01": "Terapia cardíaca", "C02": "Anti-hipertensivos", "C03": "Diuréticos", "C04": "Vasodilatadores periféricos", "C05": "Vasoprotetores",
        "C07": "Betabloqueadores", "C08": "Bloqueadores de canais de cálcio", "C09": "Atuam no sistema renina-angiotensina", "C10": "Redutores de lipídios",
        "D01": "Antifúngicos dermatológicos", "D02": "Emolientes e protetores", "D03": "Cicatrizantes", "D04": "Antipruriginosos", "D05": "Antipsoriáticos",
        "D06": "Antibióticos e quimioterápicos dermatológicos", "D07": "Corticoides dermatológicos", "D08": "Antissépticos", "D10": "Antiacneicos", "D11": "Outros dermatológicos",
        "G01": "Antiinfecciosos ginecológicos", "G02": "Outros ginecológicos", "G03": "Hormônios sexuais e moduladores", "G04": "Urológicos",
        "H01": "Hormônios hipofisários e hipotalâmicos", "H02": "Corticoides sistêmicos", "H03": "Terapia da tireoide", "H04": "Hormônios pancreáticos", "H05": "Homeostase do cálcio",
        "J01": "Antibacterianos", "J02": "Antimicóticos", "J04": "Antimicobacterianos", "J05": "Antivirais", "J06": "Soros e imunoglobulinas", "J07": "Vacinas",
        "L01": "Antineoplásicos", "L02": "Terapia endócrina oncológica", "L03": "Imunoestimulantes", "L04": "Imunossupressores",
        "M01": "Anti-inflamatórios e antirreumáticos", "M02": "Tópicos para dor articular e muscular", "M03": "Relaxantes musculares", "M04": "Antigotosos",
        "M05": "Medicamentos para doenças ósseas", "M09": "Outros musculoesqueléticos",
        "N01": "Anestésicos", "N02": "Analgésicos", "N03": "Antiepilépticos", "N04": "Antiparkinsonianos", "N05": "Psicolépticos (antipsicóticos, ansiolíticos, hipnóticos)",
        "N06": "Psicoanalépticos (antidepressivos, estimulantes)", "N07": "Outros do sistema nervoso",
        "P01": "Antiprotozoários", "P02": "Anti-helmínticos", "P03": "Ectoparasiticidas",
        "R01": "Preparações nasais", "R02": "Preparações para a garganta", "R03": "Antiasmáticos e DPOC", "R05": "Tosse e resfriado", "R06": "Anti-histamínicos", "R07": "Outros respiratórios",
        "S01": "Oftalmológicos", "S02": "Otológicos", "S03": "Oftalmológicos e otológicos",
        "V03": "Outros terapêuticos", "V04": "Diagnósticos", "V06": "Nutrientes", "V08": "Meios de contraste", "V09": "Radiodiagnóstico", "V10": "Radioterápicos"}
SAIS = re.compile(r"\b(cloridrato|cloreto|sulfato|fosfato|acetato|maleato|besilato|mesilato|tartarato|succinato|citrato|bromidrato|brometo|nitrato|fumarato|"
                  r"valerato|propionato|dipropionato|decanoato|cipionato|enantato|sodico|sodica|potassico|calcico|magnesico|monoidratado|anidro|di-?hidratado|"
                  r"hydrochloride|sulfate|phosphate|acetate|maleate|besylate|mesylate|tartrate|succinate|citrate|hydrobromide|bromide|nitrate|fumarate|sodium|potassium|calcium|"
                  r"pamoate|pamoato|embonate|tosylate|lactate|gluconate|oxalate|malate|bitartrate|dihydrate|trihydrate|hemihydrate|disodium|dimesylate|diacetate|hcl|de)\b")
FORMAS_RELACIONADAS = {
    "cypionate": ("Cipionato", "éster"), "enanthate": ("Enantato", "éster"),
    "propionate": ("Propionato", "éster"), "dipropionate": ("Dipropionato", "éster"),
    "undecanoate": ("Undecanoato", "éster"), "decanoate": ("Decanoato", "éster"),
    "valerate": ("Valerato", "éster"), "palmitate": ("Palmitato", "éster"),
    "stearate": ("Estearato", "éster"), "oleate": ("Oleato", "éster"),
    "phenpropionate": ("Fenpropionato", "éster"),
    "acetate": ("Acetato", "forma acetato"),
    "hydrochloride": ("Cloridrato", "sal"), "hydrobromide": ("Bromidrato", "sal"),
    "sulfate": ("Sulfato", "sal"), "phosphate": ("Fosfato", "sal"),
    "maleate": ("Maleato", "sal"), "besylate": ("Besilato", "sal"),
    "mesylate": ("Mesilato", "sal"), "tartrate": ("Tartarato", "sal"),
    "succinate": ("Succinato", "sal"), "citrate": ("Citrato", "sal"),
    "nitrate": ("Nitrato", "sal"), "fumarate": ("Fumarato", "sal"),
    "bromide": ("Brometo", "sal"), "chloride": ("Cloreto", "sal"),
    "pamoate": ("Pamoato", "sal"), "tosylate": ("Tosilato", "sal"),
    "lactate": ("Lactato", "sal"), "gluconate": ("Gluconato", "sal"),
    "oxalate": ("Oxalato", "sal"), "malate": ("Malato", "sal"),
    "bitartrate": ("Bitartrato", "sal"), "sodium": ("Forma sódica", "sal"),
    "potassium": ("Forma potássica", "sal"), "calcium": ("Forma cálcica", "sal"),
    "magnesium": ("Forma magnésica", "sal"), "monohydrate": ("Forma monoidratada", "hidrato"),
    "diaspartate": ("Diaspartato", "sal"), "tannate": ("Tanato", "sal"),
    "dihydrate": ("Forma di-hidratada", "hidrato"), "trihydrate": ("Forma tri-hidratada", "hidrato"),
    "hemihydrate": ("Forma hemi-hidratada", "hidrato"), "anhydrous": ("Forma anidra", "hidrato"),
    "hcl": ("Cloridrato", "sal")
}


# nomes usados no Brasil que diferem do nome em inglês/espanhol do ChEMBL
PT_NOME = {"acetaminophen": "Paracetamol", "metamizole": "Dipirona", "dipyrone": "Dipirona", "aspirin": "Ácido acetilsalicílico",
           "epinephrine": "Adrenalina", "norepinephrine": "Noradrenalina", "albuterol": "Salbutamol", "ascorbicacid": "Ácido ascórbico",
           "tranexamicacid": "Ácido tranexâmico", "folicacid": "Ácido fólico", "valproicacid": "Ácido valproico", "zoledronicacid": "Ácido zoledrônico",
           "ursodeoxycholicacid": "Ácido ursodesoxicólico", "tretinoin": "Tretinoína", "levothyroxine": "Levotiroxina", "liothyronine": "Liotironina",
           "isotretinoin": "Isotretinoína", "hydrochlorothiazide": "Hidroclorotiazida", "glyburide": "Glibenclamida", "cyclosporine": "Ciclosporina"}


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def slug(n):
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(n.lower())).strip("-")


def chave(n):
    s = sem_acento(n.lower())
    s = re.sub(r"\(.*?\)", " ", s)
    s = SAIS.sub(" ", s)
    vitamina = re.fullmatch(r"\s*vitamin(?:a)?[\s-]*([a-z]\d*)\s*", s)
    if vitamina:
        return "vitamin:" + vitamina.group(1)
    return canonico(re.sub(r"[^a-z0-9]+", "", s))


def canonico(k):
    """Aproxima grafias português/inglês/espanhol do mesmo INN (triptorrelina = triptorelin, prednisona = prednisone) só para casar nomes."""
    k = re.sub(r"(.)\1+", r"\1", k)
    return re.sub(r"(ina|ine)$", "in", re.sub(r"(ida|ide)$", "id", re.sub(r"(ona|one)$", "on", re.sub(r"(ato|ate)$", "at", k))))


def chave_exata(n):
    """Normaliza grafias comuns sem remover sais ou outras palavras do nome."""
    s = sem_acento(n.lower())
    s = re.sub(r"\(.*?\)", " ", s)
    vitamina = re.fullmatch(r"\s*vitamin(?:a)?[\s-]*([a-z]\d*)\s*", s)
    if vitamina:
        return "vitamin:" + vitamina.group(1)
    return canonico(re.sub(r"[^a-z0-9]+", "", s))


def extrair_forma(nome):
    normalizado = sem_acento(nome.lower())
    for sufixo in sorted(FORMAS_RELACIONADAS, key=len, reverse=True):
        if not normalizado.endswith(" " + sufixo):
            continue
        base = nome[:-(len(sufixo) + 1)].strip()
        return sufixo, base
    return None


def dados_forma(sufixo, ativo):
    rotulo, tipo = FORMAS_RELACIONADAS[sufixo]
    return {"g": ativo["id"], "pn": f"{rotulo} de {ativo['nome']}", "ft": tipo, "pa": ativo["nome"]}


def forma_relacionada(nome, catalogo_nomes, itens=None, item_atual=None):
    """Liga uma forma conhecida apenas quando a base restante coincide com um ativo existente."""
    extraida = extrair_forma(nome)
    if not extraida:
        return None
    sufixo, base = extraida
    chave_base = chave_exata(base)
    if chave_base in catalogo_nomes and catalogo_nomes[chave_base] is None:
        return None
    ativo = catalogo_nomes.get(chave_base)
    if not ativo and itens:
        candidatos = {}
        for item in itens:
            if item is item_atual or item.get("f") or extrair_forma(item.get("e", "")):
                continue
            if chave_base in {chave_exata(item.get("e", "")), chave_exata(item.get("n", ""))}:
                candidatos[item.get("c") or slug(item.get("n", ""))] = item
        if len(candidatos) == 1:
            pai = next(iter(candidatos.values()))
            ativo = {"id": slug(pai["n"]), "nome": pai["n"]}
    return dados_forma(sufixo, ativo) if ativo else None


def relacionar_formas(itens, catalogo_nomes, bloqueados=None):
    bloqueados = bloqueados or set()
    indice, formas = {}, {}
    for item in itens:
        chave_item = item.get("c") or slug(item.get("n", ""))
        formas[chave_item] = bool(extrair_forma(item.get("e", "")))
        for nome in (item.get("e", ""), item.get("n", "")):
            chave_nome = chave_exata(nome)
            if chave_nome:
                indice.setdefault(chave_nome, {})[chave_item] = item

    ligados = 0
    for item in itens:
        if item.get("c") in bloqueados:
            continue
        extraida = extrair_forma(item.get("e", ""))
        if not extraida:
            continue
        sufixo, base = extraida
        chave_base = chave_exata(base)
        if chave_base in catalogo_nomes and catalogo_nomes[chave_base] is None:
            continue
        ativo = catalogo_nomes.get(chave_base)
        if not ativo:
            candidatos = {
                codigo: pai for codigo, pai in indice.get(chave_base, {}).items()
                if pai is not item and codigo not in bloqueados and not pai.get("f") and not formas[codigo]
            }
            if len(candidatos) == 1:
                pai = next(iter(candidatos.values()))
                ativo = {"id": slug(pai["n"]), "nome": pai["n"]}
        if ativo:
            item.update(dados_forma(sufixo, ativo))
            ligados += 1
    return ligados


def sem_sal(n):
    """'Amlodipine Besylate' -> 'Amlodipine': a ficha do ativo não leva o nome do sal."""
    r = " ".join(w for w in n.split() if not SAIS.fullmatch(sem_acento(w.lower())))
    return r or n


PT_NOME = {canonico(k): v for k, v in PT_NOME.items()}


def get(u, tent=4):
    for i in range(tent):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json", "User-Agent": "guia-peptideos"}), timeout=120) as r:
                return json.load(r)
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            print("  retry", i, e)
            if i == tent - 1:
                raise
            time.sleep(4)


def chembl():
    out, off = [], 0
    while True:
        d = get(API + "molecule.json?max_phase=4&limit=500&offset=%d" % off)
        if not isinstance(d, dict) or not isinstance(d.get("molecules"), list) or not isinstance(d.get("page_meta"), dict):
            raise ValueError("Resposta ChEMBL sem lista de moléculas ou metadados")
        mols = d["molecules"]
        out += mols
        print("ChEMBL", len(out), "/", (d.get("page_meta") or {}).get("total_count"), flush=True)
        if not (d.get("page_meta") or {}).get("next"):
            break
        off += 500
    return out


def marcas_anvisa():
    """-> (chave da substancia unica -> marcas ativas no Brasil, referencia primeiro; lista de associacoes (marca, substancias))."""
    res, combos = {}, []
    req = urllib.request.Request(ANVISA, headers={"User-Agent": "guia-peptideos"})
    with urllib.request.urlopen(req, timeout=600) as r:
        for x in csv.DictReader(io.TextIOWrapper(r, encoding="cp1252", newline=""), delimiter=";"):
            sub = x["SUBSTANCIAS_MEDICAMENTOS"].strip()
            if x["VALIDADE_SITUACAO"] != "Ativo" or x["TIPO_AUTORIZACAO"] != "REGISTRADO" or not sub:
                continue
            cat = x["DS_TIPO_CATEGORIA_REGULATORIA"]
            if cat.startswith("Gen"):
                continue
            nome = re.sub(r"\s+", " ", x["NO_PRODUTO"]).strip()
            if re.search(r"[,+;]", sub):
                if "+" not in nome and "(" not in nome and len(nome) <= 30 and not cat.startswith(("Fito", "DINAM", "BAIXO")):
                    combos.append((nome.title(), [s.strip() for s in re.split(r"[,+;]", sub) if s.strip()]))
                continue
            k = chave(sub)
            if not k or chave(nome).startswith(k[:6]) or "(" in nome or len(nome) > 28:
                continue
            res.setdefault(k, {}).setdefault(nome.title(), 0 if cat == "Novo" else 1)
    return {k: [n for n, _ in sorted(v.items(), key=lambda kv: (kv[1], kv[0]))] for k, v in res.items()}, combos


def fda_combos():
    """Marcas dos EUA com 2 ou mais principios ativos (openFDA Drugs@FDA)."""
    out, skip = [], 0
    while skip <= 25000:
        d = get("https://api.fda.gov/drug/drugsfda.json?limit=1000&skip=%d" % skip, tent=3)
        if not isinstance(d, dict) or not isinstance(d.get("results"), list):
            raise ValueError("Resposta openFDA sem lista de resultados")
        res = d["results"]
        total = (d.get("meta") or {}).get("results", {}).get("total")
        if not isinstance(total, int) or not res:
            raise ValueError("Resposta openFDA incompleta")
        for a in res:
            for p in a.get("products") or []:
                ings = [i["name"] for i in p.get("active_ingredients") or [] if i.get("name")]
                if len(ings) >= 2 and p.get("brand_name") and p.get("marketing_status") != "Discontinued":
                    out.append((titulo(p["brand_name"]), ings))
        print("FDA", skip, len(out), flush=True)
        skip += 1000
        if skip >= total:
            break
    return out


def catalogo():
    return indice_catalogo(atualizar.catalogo(), chave, False)


def catalogo_nomes():
    return indice_catalogo(atualizar.catalogo(), chave_exata, True)


def indice_catalogo(itens, normalizar, incluir_nome):
    grupos = {}
    for nome, _, _ in itens:
        k = normalizar(nome)
        if k:
            grupos.setdefault(k, {})[slug(nome)] = nome
    return {
        k: ({"id": s, "nome": nome} if incluir_nome else s)
        if len(grupo) == 1 and not k.startswith("vitamin:") else None
        for k, grupo in grupos.items()
        for s, nome in [next(iter(grupo.items()))]
    }


def correspondencia_catalogo(chaves, indice):
    encontrados = {indice[k] for k in chaves if k in indice and indice[k] is not None}
    ambiguo = any(k.startswith("vitamin:") or (k in indice and indice[k] is None) for k in chaves) or len(encontrados) > 1
    return (None, True) if ambiguo else (next(iter(encontrados), None), False)


def dados_anteriores():
    arquivo = RAIZ / "dados" / "medicamentos.js"
    if not arquivo.exists():
        return {}, {}
    texto = arquivo.read_text(encoding="utf-8")
    m = re.fullmatch(r"\s*const MEDICAMENTOS\s*=\s*(\{.*\})\s*;\s*", texto, re.S)
    if not m:
        raise ValueError("dados/medicamentos.js em formato inválido; coleta anterior preservada")
    dados = json.loads(m.group(1))
    itens = dados.get("itens")
    if not isinstance(itens, list):
        raise ValueError("dados/medicamentos.js sem lista de itens; coleta anterior preservada")
    combos = dados.get("combos", [])
    if not isinstance(combos, list):
        raise ValueError("dados/medicamentos.js sem lista de associações; coleta anterior preservada")
    anteriores, associacoes = {}, {}
    for item in itens:
        if (not isinstance(item, dict) or not isinstance(item.get("c"), str)
                or not re.fullmatch(r"CHEMBL\d+", item["c"])
                or not isinstance(item.get("n"), str) or not slug(item["n"])
                or item["c"] in anteriores):
            raise ValueError("Medicamento anterior inválido ou com identificador duplicado; coleta anterior preservada")
        anteriores[item["c"]] = item
    for combo in combos:
        if (not isinstance(combo, list) or not combo or not isinstance(combo[0], str)
                or not slug(combo[0]) or slug(combo[0]) in associacoes):
            raise ValueError("Associação anterior inválida ou duplicada; coleta anterior preservada")
        associacoes[slug(combo[0])] = combo
    return anteriores, associacoes


def titulo(n):
    return " ".join(p.capitalize() if p.isupper() else p for p in n.split())


def main():
    cat = catalogo()
    cat_nomes = catalogo_nomes()
    anteriores, combos_anteriores = dados_anteriores()
    mols = chembl()
    anv, combos_br = ({}, []) if "--sem-anvisa" in sys.argv else marcas_anvisa()
    core = RAIZ / "js" / "core.js"
    t = core.read_bytes().decode("utf-8")
    bloco_marcas = re.search(re.escape(INI) + r"\s*const MARCAS_AUTO = (\{.*?\});\s*" + re.escape(FIM), t, re.S)
    if not bloco_marcas:
        raise ValueError("Bloco de marcas anteriores não encontrado; coleta anterior preservada")
    marcas_anteriores = json.loads(bloco_marcas.group(1))
    itens, vistos, marcas_cat, conflitos = [], {}, {}, []
    ids_fonte = set()
    bloqueados, marcas_bloqueadas = set(), set()
    preparados, por_endereco, chaves_bloqueadas = [], {}, set()
    for m in mols:
        en = m.get("pref_name")
        if not en:
            continue
        codigo = m.get("molecule_chembl_id")
        if not isinstance(codigo, str) or not re.fullmatch(r"CHEMBL\d+", codigo):
            raise ValueError(f"Identificador ChEMBL inválido para {en!r}; coleta anterior preservada")
        if codigo in ids_fonte:
            raise ValueError(f"Identificador ChEMBL duplicado no lote: {codigo}; coleta anterior preservada")
        ids_fonte.add(codigo)
        syn = m.get("molecule_synonyms") or []
        es = next((s["molecule_synonym"] for s in syn if s["syn_type"] == "INN_SPANISH"), None)
        nome = PT_NOME.get(chave(en)) or titulo(sem_sal(es or en))
        chaves = {chave(en), chave(nome)} - {""}
        s = slug(nome)
        if not s:
            raise ValueError(f"Nome de medicamento inválido para {codigo}; coleta anterior preservada")
        preparados.append((m, en, codigo, syn, nome, chaves, s))
        por_endereco.setdefault(s, []).append(codigo)
    for m, en, codigo, syn, nome, chaves, s in preparados:
        slug_cat, ambiguo = correspondencia_catalogo(chaves, cat)
        colisao = len(por_endereco[s]) > 1
        if ambiguo or colisao:
            anterior = anteriores.get(codigo)
            conflito = {"chembl": codigo, "nome_fonte": en,
                              "nome_proposto": nome, "chaves": sorted(chaves),
                              "acao": "registro anterior preservado" if anterior else "candidato pendente"}
            if colisao:
                conflito.update({"endereco_compartilhado": s, "identificadores": sorted(por_endereco[s]),
                                 "dados_fonte": m})
            conflitos.append(conflito)
            chaves_bloqueadas.update(chaves)
            if slug_cat in marcas_anteriores:
                marcas_cat[slug_cat] = marcas_anteriores[slug_cat]
                marcas_bloqueadas.add(slug_cat)
            if anterior:
                if slug(anterior["n"]) in vistos:
                    raise ValueError("Registro anterior ambíguo conflita com outro medicamento: " + anterior["n"])
                itens.append(anterior)
                vistos[slug(anterior["n"])] = codigo
                bloqueados.add(anterior["c"])
                chaves_bloqueadas.update({chave(anterior.get("e", "")), chave(anterior["n"])} - {""})
                if anterior.get("f") in marcas_anteriores:
                    marcas_cat[anterior["f"]] = marcas_anteriores[anterior["f"]]
                    marcas_bloqueadas.add(anterior["f"])
            continue
        br = next((anv[k] for k in chaves if k in anv), [])
        if s in vistos:
            raise ValueError(
                f"Medicamentos com o mesmo endereço {s!r}: {vistos[s]} e {codigo}; "
                "coleta anterior preservada, requer validação"
            )
        vistos[s] = codigo
        comerciais = sorted({s["molecule_synonym"].strip().title() for s in syn if s["syn_type"] == "TRADE_NAME" and len(s["molecule_synonym"]) < 32})
        todas = []
        for n in br[:10] + comerciais:
            if chave(n) not in chaves and not any(n.lower() == x.lower() or n.lower().startswith(x.lower() + " ") for x in todas):
                todas.append(n)
        atc = (m.get("atc_classifications") or [""])[0]
        vias = [v for v, c in (("oral", m.get("oral")), ("injetável", m.get("parenteral")), ("tópico", m.get("topical"))) if c]
        it = {"n": nome, "e": en.title(), "m": todas[:30], "a": atc, "y": m.get("first_approval"), "v": vias, "c": m["molecule_chembl_id"]}
        if m.get("molecule_type") != "Small molecule":
            it["b"] = 1
        if str(m.get("black_box_warning")) in ("1", "True"):
            it["cx"] = 1
        if m.get("withdrawn_flag"):
            it["r"] = 1
        if slug_cat:
            it["f"] = slug_cat
            if slug_cat not in marcas_bloqueadas:
                marcas_cat[slug_cat] = todas[:30]
        itens.append(it)
    relacionar_formas(itens, cat_nomes, bloqueados)
    itens.sort(key=lambda i: slug(i["n"]))
    # associacoes: marca com 2+ principios ativos, ligada as fichas de cada ativo
    candidatos_por_chave = {}
    for i in itens:
        for k in {chave(i["e"]), chave(i["n"])} - {""}:
            candidatos_por_chave.setdefault(k, set()).add(i.get("g") or i.get("f") or slug(i["n"]))
    alvo_de = {k: next(iter(ids)) if len(ids) == 1 else None for k, ids in candidatos_por_chave.items()}
    for k in chaves_bloqueadas:
        alvo_de[k] = None
    existentes = {slug(i["n"]) for i in itens}
    combos, vistos_c = [], set()
    for marca, ings in combos_br + ([] if "--sem-fda" in sys.argv else fda_combos()):
        s = slug(marca)
        if not s or s in existentes:
            continue
        if any((chave(x) in cat and cat[chave(x)] is None)
               or (chave(x) in alvo_de and alvo_de[chave(x)] is None) for x in ings):
            anterior = combos_anteriores.get(s)
            conflitos.append({"associacao": marca, "ingredientes": ings,
                              "acao": "associação anterior preservada" if anterior else "associação pendente"})
            if anterior:
                combos.append(anterior)
                existentes.add(s)
            continue
        ids = list(dict.fromkeys(alvo_de[chave(x)] for x in ings if chave(x) in alvo_de))
        faltam = [titulo(x.lower()) for x in ings if chave(x) not in alvo_de]
        if len(ids) < 2 or (s, tuple(sorted(ids))) in vistos_c or chave(marca).startswith(chave(ings[0])[:6]):
            continue
        vistos_c.add((s, tuple(sorted(ids))))
        existentes.add(s)
        combos.append([marca, ids, faltam] if faltam else [marca, ids])
    combos.sort(key=lambda c: slug(c[0]))
    print("associacoes:", len(combos))
    saida = {"geradoEm": time.strftime("%Y-%m-%d"), "fontes": ["ChEMBL", "Anvisa (dados abertos)", "openFDA"], "combos": combos,
             "atc1": ATC1, "atc2": {k: v for k, v in ATC2.items() if any(i["a"].startswith(k) for i in itens)}, "itens": itens}
    relatorio = RAIZ / "tools" / "novos" / "conflitos-medicamentos.json"
    relatorio.parent.mkdir(parents=True, exist_ok=True)
    relatorio.write_text(json.dumps({"aviso": "Correspondências ambíguas não foram resolvidas automaticamente.",
                                     "candidatos": conflitos}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if conflitos:
        print("PENDENTES: %d conflitos de identidade em medicamentos; veja %s" % (len(conflitos), relatorio))
    (RAIZ / "dados" / "medicamentos.js").write_text("const MEDICAMENTOS = " + json.dumps(saida, ensure_ascii=False, separators=(",", ":")) + ";\n", "utf-8")
    print("medicamentos:", len(itens), "| ligados a fichas:", len(marcas_cat), "| com marcas:", sum(1 for i in itens if i["m"]))

    bloco = INI + "\nconst MARCAS_AUTO = " + json.dumps({k: v for k, v in sorted(marcas_cat.items()) if v}, ensure_ascii=False, separators=(",", ":")) + ";\n" + FIM
    if INI in t:
        t = re.sub(re.escape(INI) + r".*?" + re.escape(FIM), lambda _: bloco, t, flags=re.S)
    else:
        t = t.replace("const SINONIMOS = {", bloco + "\nconst SINONIMOS = {", 1)
    core.write_bytes(t.encode("utf-8"))


if __name__ == "__main__":
    main()
