"""Gera fichas 'dados automaticos' a partir do ChEMBL para os itens de tools/novos/_chembl_pep.json.
Uso: python tools\\auto_fichas.py [--fase-min 1]  -> grava tools\\novos\\novos_auto_<n>.py"""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from faltam_chembl import get, API  # noqa

NOVOS = Path(__file__).resolve().parent / "novos"
FASE = {4: "Aprovado", 3: "Fase 3", 2: "Fase 2", 1: "Fase 1"}
EXC = re.compile(r"(cog\b|theophylline|aminophylline|dactinomycin|carfilzomib|protein|prothrombin|romidepsin|trolamine|"
                 r"efgartigimod|tagraxofusp|cenegermin|fusp\b|\bLH \(|menotropins|lutropin|follitropin|trafermin|desirudin)", re.I)


def gravar_candidatos(pasta, nome, texto):
    base = Path(nome)
    if base.name != nome or base.suffix != ".py":
        raise ValueError("Nome de arquivo de candidatos inválido")
    numero = 1
    while True:
        sufixo = "" if numero == 1 else f"_{numero}"
        caminho = pasta / f"{base.stem}{sufixo}.py"
        try:
            with caminho.open("x", encoding="utf-8") as arquivo:
                arquivo.write(texto)
            return caminho
        except FileExistsError:
            numero += 1


def cat_de(moa, ind, fase):
    t = (moa + " " + ind).lower()
    if re.search(r"bacteri|antibiotic|cell wall|ribosom", t):
        return "Antimicrobiano"
    if re.search(r"interferon|interleukin|tumou?r necrosis|tnf|cd\d+|immun|cytokine|colony.stimulating|erythropoie|thrombopoie", t):
        return "Imunomodulador"
    if re.search(r"opioid", t):
        return "Opioide"
    if re.search(r"tumor|cancer|neoplas|carcinoma|leuk|lymphom|myeloma", t):
        return "Antitumoral"
    if re.search(r"diabet|obes|insulin|glucagon|glp-1", t):
        return "Metabolismo"
    if re.search(r"heart|hypertens|thromb|coagul|platelet|angiotensin|natriuretic", t):
        return "Cardiovascular"
    if re.search(r"gonadotropin|gnrh|lhrh|oxytocin|vasopressin|growth hormone|somatostatin|calcitonin|parathyroid|thyrotropin|corticotropin|hormone", t):
        return "Hormônio"
    return "Experimental"


def titulo(n):
    return " ".join(p.capitalize() if p.isupper() else p for p in n.split())


def uma(x):
    mol = get(API + "molecule/%s.json" % x["chembl"])
    mec = get(API + "mechanism.json?molecule_chembl_id=%s&limit=10" % x["chembl"]).get("mechanisms", [])
    ind = get(API + "drug_indication.json?molecule_chembl_id=%s&limit=30" % x["chembl"]).get("drug_indications", [])
    moas = []
    for m in mec:
        s = (m.get("mechanism_of_action") or "").strip()
        if s and s not in moas:
            moas.append(s)
    inds = []
    for i in sorted(ind, key=lambda i: -(float(i.get("max_phase_for_ind") or 0))):
        h = i.get("mesh_heading") or i.get("efo_term")
        if h and h not in inds:
            inds.append(h)
    return x, mol, moas, inds[:8]


def ficha(x, mol, moas, inds, bio=False):
    fase_n = int(float(x["fase"]))
    nome = titulo(x["nome"])
    retirado = bool(mol.get("withdrawn_flag"))
    caixa = str(mol.get("black_box_warning")) in ("1", "True", "true")
    ano = mol.get("first_approval")
    fase = "Descontinuado" if retirado else FASE[fase_n]
    moa_txt = "; ".join(moas) if moas else ""
    ind_txt = ", ".join(inds)
    if fase_n == 4:
        status = "Aprovado em pelo menos um país segundo o ChEMBL%s; o status varia por país, então confira o órgão regulador (FDA, EMA, Anvisa)." % (" (primeira aprovação registrada: %s)" % ano if ano else "")
    else:
        status = ("O ChEMBL registra fase máxima de desenvolvimento %d; isso não confirma aprovação, desenvolvimento ativo "
                  "ou situação regulatória atual para uma indicação ou país. Consulte os registros oficiais.") % fase_n
    if retirado:
        status = "Retirado do mercado em pelo menos um país segundo o ChEMBL. " + status
    mec = ("Segundo o ChEMBL: %s." % moa_txt) if moa_txt else "O mecanismo não está catalogado no ChEMBL para este item; consulte as fontes."
    ev = "Ficha de dados automáticos, sem avaliação editorial da qualidade das evidências. Fase máxima de desenvolvimento no ChEMBL: %d.%s" % (
        fase_n, (" Indicações registradas: %s." % ind_txt) if ind_txt else "")
    riscos = "Os riscos não foram organizados automaticamente; consulte a bula ou o órgão regulador."
    if caixa:
        riscos = "O ChEMBL registra alerta de caixa preta (boxed warning) para este composto; leia a bula. " + riscos
    return {
        "nome": nome, "termo_en": x["nome"].lower(), "sinonimos": x.get("sinonimos", []),
        "categoria": cat_de(moa_txt, ind_txt, fase_n), "fase": fase,
        "status": status, "mecanismo": mec, "evidencia": ev, "riscos": riscos,
        "fontes": ["ChEMBL %s (https://www.ebi.ac.uk/chembl/compound_report_card/%s/)" % (x["chembl"], x["chembl"]), "ClinicalTrials.gov", "openFDA / EMA"],
        "oque": ("Proteína terapêutica (biológico, molécula grande) catalogada no ChEMBL%s." if bio else "Peptídeo ou composto peptídico catalogado no ChEMBL%s.") % ((", indicada em: %s" % ind_txt) if ind_txt else ""),
        "beneficios": "Esta ficha foi gerada a partir de bases oficiais e ainda não tem texto editorial sobre benefícios; veja as indicações e as fontes.",
        "det": {
            "oque": "Ficha gerada automaticamente a partir do ChEMBL. %s" % (("Indicações registradas: %s." % ind_txt) if ind_txt else "Não há indicações registradas na base."),
            "age": [mec if moa_txt else "Mecanismo ainda não organizado nesta ficha.", "Os detalhes de como age ainda não foram revisados editorialmente.", "Consulte a bula, o ChEMBL e as publicações para o mecanismo completo."],
            "hist": ("Primeira aprovação registrada: %s." % ano) if ano else "Sem data de aprovação registrada na base.",
            "estudos": "Fase máxima de desenvolvimento registrada: %d. Consulte o ClinicalTrials.gov para ensaios em andamento." % fase_n,
            "evitar": "Consulte a bula e um profissional de saúde; esta ficha automática não lista contraindicações.",
        },
        "timeline": [[int(ano), "Primeira aprovação registrada no ChEMBL"]] if ano else [],
        "familia": "peptideos-terapeuticos", "alvos": [], "auto": True,
    }


EXC_BIO = re.compile(r"(theophylline|aminophylline|dactinomycin|trolamine|chromated|romidepsin|carfilzomib)", re.I)
EXC_PEP2 = re.compile(r"(diamfenetide|glisentide|diclometide|capromab|pendetide|nosiheptide)", re.I)


def main():
    bio = "--biologicos" in sys.argv
    pep2 = "--peptideos" in sys.argv
    fmin = int(sys.argv[sys.argv.index("--fase-min") + 1]) if "--fase-min" in sys.argv else 1
    arq = "_chembl_pep_faltam.json" if pep2 else "_chembl_faltam.json" if bio else "_chembl_pep.json"
    lista = json.loads((NOVOS / arq).read_text("utf-8"))
    exc = EXC_PEP2 if pep2 else EXC_BIO if bio else EXC
    lista = [x for x in lista if int(float(x["fase"])) >= fmin and not exc.search(x["nome"])]
    print("itens:", len(lista))
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(uma, lista))
    pref = "novos_pep2_" if pep2 else "novos_bio_" if bio else "novos_auto_"
    fichas = [ficha(*r, bio=bio) for r in res]
    for i in range(0, len(fichas), 25):
        txt = "# gerado por tools/auto_fichas.py (dados do ChEMBL)\nNOVOS = " + json.dumps(fichas[i:i + 25], ensure_ascii=False, indent=1) + "\n"
        txt = txt.replace(": true", ": True").replace(": false", ": False").replace(": null", ": None")
        gravar_candidatos(NOVOS, "%s%d.py" % (pref, i // 25 + 1), txt)
    print("arquivos:", (len(fichas) + 24) // 25)


if __name__ == "__main__":
    main()
