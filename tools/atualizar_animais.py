"""Descobre compostos associados a estudos em animais no ChEMBL."""
import argparse
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import atualizar_laboratorio as laboratorio

ESTADO = TOOLS.parent / "dados" / "busca-animais.json"
ANIMAIS = {
    "Mus musculus": r"mice|mouse|murine",
    "Rattus norvegicus": r"rats?|rodents?",
    "Canis lupus familiaris": r"dogs?|beagles?|canines?",
    "Oryctolagus cuniculus": r"rabbits?",
    "Cavia porcellus": r"guinea pigs?",
    "Mesocricetus auratus": r"hamsters?",
    "Sus scrofa": r"pigs?|swine|porcine",
    "Macaca mulatta": r"monkeys?|macaques?|rhesus",
    "Danio rerio": r"zebrafish",
}
EXCLUI = re.compile(r"\bin\s+vitro\b|\bex\s+vivo\b|\bisolated\b|\bcells?\b|\btissues?\b|homogenate|microsomes?|slices?", re.I)


def ensaio_valido(ensaio, termo):
    descricao = ensaio.get("description") or ""
    animal = ANIMAIS.get(ensaio.get("assay_organism"))
    if (not animal or not re.fullmatch(r"CHEMBL\d+", ensaio.get("assay_chembl_id") or "")
            or ensaio.get("bao_label") != "organism-based format" or EXCLUI.search(descricao)):
        return False
    tema = re.search(r"\b(?:anti)?obesity\b" if termo == "obesity" else r"\b" + re.escape(termo) + r"\b",
                     descricao, re.I)
    em_animais = re.search(r"\bin\s+vivo\b", descricao, re.I) or re.search(
        r"\b(?:in|using|treated|dosed)\b[^.;]{0,60}\b(?:" + animal + r")\b", descricao, re.I)
    return bool(tema and em_animais)


def ficha(c):
    contexto = f"Encontrado em busca temática de estudo em animais sobre {c['tema']}."
    observacao = f"O ChEMBL associa este composto ao ensaio {c['ensaio']} em {c['organismo']}; a ficha não interpreta os resultados."
    status = (f"{contexto} A fase exibida vem do ChEMBL quando disponível; a fase em investigação não identifica "
              "o estágio máximo. Aprovação depende do país e da indicação. Confirme a identidade e o contexto na fonte.")
    riscos = "Benefícios, eventos adversos, interações e segurança em pessoas não foram avaliados nesta ficha automática."
    return {
        "nome": c["nome"], "termo_en": c["nome"].lower(), "sinonimos": c["nomes"][1:],
        "categoria": "Experimental", "fase": c["fase"], "tipo": "desconhecido",
        "familia": None, "auto": "chembl_animais", "status": status,
        "mecanismo": "Mecanismo não confirmado nesta ficha.",
        "evidencia": f"{observacao} Um estudo em animais não comprova eficácia ou segurança em pessoas.",
        "riscos": riscos,
        "fontes": [f"https://www.ebi.ac.uk/chembl/assay_report_card/{c['ensaio']}/",
                   f"https://www.ebi.ac.uk/chembl/compound_report_card/{c['chembl']}/"],
        "oque": "Composto associado a um estudo em animais no ChEMBL; sua identidade deve ser conferida na fonte.",
        "beneficios": "Benefícios não avaliados automaticamente; consulte o ensaio e a publicação original.",
        "det": {"oque": contexto, "age": ["Mecanismo não confirmado nesta ficha."],
                "hist": "Histórico e situação regulatória não foram confirmados.",
                "estudos": observacao, "evitar": riscos},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=10)
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    laboratorio.executar(ESTADO, ensaio_valido, ficha, "animais", args.limite, args.simular)


if __name__ == "__main__":
    main()
