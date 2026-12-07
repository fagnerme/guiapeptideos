"""Descobre intervenções codificadas em estudos temáticos do ClinicalTrials.gov."""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
RAIZ = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import atualizar
import atualizar_chembl
import coletar_alvos
import coletar_sinonimos
import gerar_fichas

ESTADO = RAIZ / "dados" / "busca-tematica.json"
NOVOS = TOOLS / "novos"
API = "https://clinicaltrials.gov/api/v2/studies"
TEMAS = {
    "metabolismo e obesidade": "obesity OR diabetes OR dyslipidemia",
    "hormônios e reprodução": "endocrine OR infertility OR reproductive",
    "longevidade e mitocôndrias": "aging OR mitochondrial",
    "músculos e recuperação": "muscle OR exercise",
    "pele e reparo": "skin OR wound",
    "sistema nervoso e dor": "neurological OR cognition OR pain",
    "imunidade e infecções": "immune OR infection",
    "gastrointestinal": "gastrointestinal OR intestinal",
    "coração e circulação": "cardiovascular OR heart",
    "câncer": "cancer OR neoplasm",
}
CONDICOES = {
    "metabolismo e obesidade": r"obes|overweight|diabet|glycemi|hypertriglycer|dyslipid|lipid|weight",
    "hormônios e reprodução": r"endocrin|infertil|fertil|gonad|hypogonad|hormon|reproduc|menopaus|ovarian|testosteron|estrogen",
    "longevidade e mitocôndrias": r"\baging\b|\bageing\b|senescen|mitochondri|oxidative",
    "músculos e recuperação": r"muscle|muscular|myopath|sarcopen|exercise|fatigue|cachexia",
    "pele e reparo": r"skin|dermat|wound|alopec|eczema|psorias|ulcer|scar|acne",
    "sistema nervoso e dor": r"brain|neuro|neuropath|alzheimer|parkinson|pain|cognit|migraine|dementia|depress|anxiety",
    "imunidade e infecções": r"immun|infection|infectious|sepsis|bacter|viral|virus|herpes|fungal",
    "gastrointestinal": r"gastrointestin|intestin|bowel|colitis|crohn|digestive|hepatic|liver",
    "coração e circulação": r"cardiac|heart|cardiovascular|coronary|vascular|hypertens|stroke|atheroscleros|thromb",
    "câncer": r"cancer|neoplas|tumou?r|lymphoma|leukemia|carcinoma|sarcoma|oncolog|myeloma|malignan",
}
CODIGO = re.compile(r"^[A-Z]{2,8}[- ]?\d{3,8}[A-Z]?$", re.I)
COMBINACAO = re.compile(r"\b(combination|combined|coadministered|co-administered|plus)\b", re.I)
FORA_ESCOPO = re.compile(r"vaccine|vaccination|gene therapy|gene transfer|viral vector|adeno.associated|cell therapy", re.I)
FASES_ESTUDO = {"EARLY_PHASE1": "fase inicial 1", "PHASE1": "fase 1", "PHASE2": "fase 2",
                "PHASE3": "fase 3", "PHASE4": "fase 4"}


def candidato(estudo, tema):
    p = estudo.get("protocolSection") or {}
    nct = (p.get("identificationModule") or {}).get("nctId", "")
    design = p.get("designModule") or {}
    if not re.fullmatch(r"NCT\d{8}", nct) or design.get("studyType") != "INTERVENTIONAL":
        return None
    condicoes = (p.get("conditionsModule") or {}).get("conditions") or []
    if not any(isinstance(c, str) and re.search(CONDICOES[tema], c, re.I) for c in condicoes):
        return None
    intervencoes = (p.get("armsInterventionsModule") or {}).get("interventions") or []
    ativas = [i for i in intervencoes if i.get("type") in ("DRUG", "BIOLOGICAL")
              and not re.fullmatch(r"placebo(?:\s+.*)?", (i.get("name") or "").strip(), re.I)]
    if len(ativas) != 1:
        return None
    item = ativas[0]
    nome = (item.get("name") or "").strip()
    descricao = item.get("description") or ""
    identificacao = p.get("identificationModule") or {}
    titulos = " ".join(identificacao.get(k) or "" for k in ("briefTitle", "officialTitle"))
    resumo = (p.get("descriptionModule") or {}).get("briefSummary") or ""
    if (not CODIGO.fullmatch(nome) or COMBINACAO.search(descricao)
            or FORA_ESCOPO.search(descricao + " " + titulos + " " + resumo)):
        return None
    nomes = [nome] + [n.strip() for n in (item.get("otherNames") or []) if isinstance(n, str) and n.strip()]
    fases = [FASES_ESTUDO[f] for f in (design.get("phases") or []) if f in FASES_ESTUDO]
    return {"nome": nome.upper(), "nomes": nomes, "nct": nct, "tema": tema, "fases": fases}


def ficha(c):
    fases = ", ".join(c["fases"]) if c["fases"] else "fase não informada"
    estudo = f"https://clinicaltrials.gov/study/{c['nct']}"
    contexto = f"Encontrada em busca temática sobre {c['tema']}; confira as condições e intervenções no registro."
    observacao = f"O registro {c['nct']} informa {fases} para o estudo, não necessariamente para todas as intervenções."
    aviso = "A composição, a identidade química e a situação regulatória desta intervenção precisam ser confirmadas; o registro não comprova aprovação."
    riscos = "Benefícios, eventos adversos, interações e segurança não foram avaliados nesta ficha automática."
    return {
        "nome": c["nome"], "termo_en": c["nome"].lower(), "categoria": "Experimental",
        "fase": "Em investigação", "tipo": "desconhecido", "familia": None, "auto": "ctgov",
        "status": f"{contexto} {aviso}", "mecanismo": "Mecanismo não confirmado nesta ficha.",
        "evidencia": f"{contexto} {observacao} A existência do estudo não comprova benefício ou segurança.",
        "riscos": riscos, "fontes": [estudo],
        "oque": "Código de intervenção em um estudo registrado; pode não identificar isoladamente uma substância.",
        "beneficios": "Benefícios não avaliados automaticamente; consulte o registro e as publicações.",
        "det": {"oque": contexto, "age": ["Mecanismo não confirmado nesta ficha."],
                "hist": "Histórico e situação regulatória não foram confirmados.",
                "estudos": observacao, "evitar": riscos},
    }


def chaves_catalogo(dados):
    nomes = {coletar_sinonimos.chave(valor) for nome, _, termo in atualizar.catalogo()
             for valor in (nome, termo) if valor}
    slugs = set()
    for p in dados["P"]:
        nomes.add(coletar_sinonimos.chave(p["nome"]))
        slugs.add(atualizar.slug(p["nome"]))
        for fonte in p.get("fontes") or []:
            if isinstance(fonte, str):
                nomes.update(coletar_sinonimos.chave(c) for c in re.findall(r"\bCHEMBL\d+\b", fonte, re.I))
        for forma in p.get("_formas") or []:
            if forma.get("nome"):
                nomes.add(coletar_sinonimos.chave(forma["nome"]))
    sinonimos_chembl = RAIZ / "dados" / "sinonimos-chembl.json"
    if sinonimos_chembl.exists():
        registros = json.loads(sinonimos_chembl.read_text(encoding="utf-8"))["itens"]
        nomes.update(coletar_sinonimos.chave(r["chembl"]) for s, r in registros.items()
                     if s in slugs and r.get("situacao") == "encontrado")
    extra = (RAIZ / "dados" / "data-extra.js").read_text(encoding="utf-8")
    for bloco in re.findall(r"Object\.assign\(SINONIMOS_AUTO,\s*(\{[^\n]*\})\);", extra):
        nomes.update(coletar_sinonimos.chave(n) for aliases in json.loads(bloco).values() for n in aliases if n)
    return nomes


def selecionar(fila, conhecidos):
    resultado, vistos = [], set(conhecidos)
    for c in fila:
        chaves = {coletar_sinonimos.chave(n) for n in c["nomes"] if n}
        if not chaves or chaves & vistos:
            continue
        vistos.update(chaves)
        resultado.append(c)
    return resultado


def conferir_sinonimos(fila):
    resultado = []
    for c in fila:
        if not c.get("verificado"):
            consulta = coletar_sinonimos.consulta((c["nome"], "", c["nome"]))
            if consulta["situacao"] == "ambiguo":
                print(f"Identidade ambígua no ChEMBL; não importado: {c['nome']}", flush=True)
                continue
            c["nomes"] = list(dict.fromkeys(c["nomes"] + consulta.get("sinonimos", [])))
            c["verificado"] = True
        resultado.append(c)
    return resultado


def buscar(estado):
    paginas = dict(estado.get("paginas", {}))
    fila = list(estado.get("fila", []))
    for tema, termo in TEMAS.items():
        parametros = {"query.cond": termo, "pageSize": 40, "sort": "LastUpdatePostDate:desc", "format": "json"}
        if paginas.get(tema):
            parametros["pageToken"] = paginas[tema]
        dados = coletar_alvos.pedir(API + "?" + urllib.parse.urlencode(parametros))
        if not isinstance(dados.get("studies"), list):
            raise ValueError(f"ClinicalTrials.gov retornou resposta inválida para {tema}")
        for estudo in dados["studies"]:
            c = candidato(estudo, tema)
            if c:
                fila.append(c)
        paginas[tema] = dados.get("nextPageToken")
        print(f"{tema}: {len(dados['studies'])} registros examinados", flush=True)
    return {"paginas": paginas, "fila": fila}


def importar(fichas, antes, prefixo="tematica"):
    if not fichas:
        return 0
    backups = {RAIZ / n: (RAIZ / n).read_bytes() for n in atualizar_chembl.ARQ}
    marcador = NOVOS / "_mesclados.json"
    marcador_anterior = marcador.read_bytes() if marcador.exists() else None
    arquivo = NOVOS / ("novos_" + prefixo + "_" + time.strftime("%Y%m%d%H%M%S") + ".py")
    with arquivo.open("x", encoding="utf-8") as f:
        f.write("# Gerado de registros públicos; conteúdo sem revisão editorial.\nNOVOS = ")
        f.write(repr(fichas) + "\n")
    try:
        resultado = subprocess.run([sys.executable, str(TOOLS / "mesclar_novos.py")],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        print(resultado.stdout, end="")
        if resultado.stderr:
            print(resultado.stderr, file=sys.stderr, end="")
        achado = re.search(r"mesclados:\s*(\d+)", resultado.stdout)
        quantidade = int(achado.group(1)) if achado else 0
        depois = atualizar_chembl.contar()
        if resultado.returncode or quantidade != len(fichas) or depois != antes + quantidade:
            raise RuntimeError(f"Mesclagem inválida: catálogo {antes} -> {depois}, esperados {len(fichas)} novos itens")
        catalogo = (RAIZ / "dados" / "data.js").read_text(encoding="utf-8")
        if any("P(" + json.dumps(f["nome"], ensure_ascii=False) + "," not in catalogo for f in fichas):
            raise RuntimeError("Mesclagem não incluiu todas as intervenções selecionadas")
    except Exception:
        for caminho, conteudo in backups.items():
            caminho.write_bytes(conteudo)
        if marcador_anterior is None:
            marcador.unlink(missing_ok=True)
        else:
            marcador.write_bytes(marcador_anterior)
        arquivo.unlink(missing_ok=True)
        raise
    return quantidade


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=10)
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {"paginas": {}, "fila": []}
    dados = gerar_fichas.despejar()
    if not dados or not isinstance(dados.get("P"), list):
        raise RuntimeError("Não foi possível carregar o catálogo no navegador; importação cancelada")
    conhecidos = chaves_catalogo(dados)
    estado["fila"] = selecionar(estado.get("fila", []), conhecidos)
    if len(estado["fila"]) < args.limite:
        estado = buscar(estado)
        estado["fila"] = selecionar(estado["fila"], conhecidos)
        estado["fila"] = selecionar(conferir_sinonimos(estado["fila"]), conhecidos)
    escolhidos = estado["fila"][:args.limite]
    print(f"Candidatos: {len(estado['fila'])}; selecionados: {len(escolhidos)}")
    for c in escolhidos:
        print(f"  {c['nome']} | {c['nct']} | {c['tema']}")
    if args.simular:
        return
    quantidade = importar([ficha(c) for c in escolhidos], len(dados["P"]))
    estado["fila"] = estado["fila"][quantidade:]
    coletar_sinonimos.gravar_atomico(ESTADO, json.dumps(estado, ensure_ascii=False, indent=2) + "\n")
    print(f"Importados: {quantidade}; pendentes: {len(estado['fila'])}")


if __name__ == "__main__":
    main()
