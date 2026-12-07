"""Descobre compostos associados a ensaios celulares in vitro no ChEMBL."""
import argparse
import json
import re
import sys
import urllib.parse
from itertools import zip_longest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
RAIZ = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import atualizar_tematica as tematica
import coletar_alvos
import coletar_sinonimos
import gerar_fichas

ESTADO = RAIZ / "dados" / "busca-laboratorio.json"
TEMAS = {
    "metabolismo e obesidade": "obesity",
    "hormônios e reprodução": "hormone",
    "longevidade e mitocôndrias": "aging",
    "músculos e recuperação": "muscle",
    "pele e reparo": "skin",
    "sistema nervoso e dor": "neuron",
    "imunidade e infecções": "immune",
    "gastrointestinal": "intestinal",
    "coração e circulação": "cardiac",
    "câncer": "cancer",
}


def ensaio_valido(ensaio, termo):
    descricao = ensaio.get("description") or ""
    return (re.fullmatch(r"CHEMBL\d+", ensaio.get("assay_chembl_id") or "") is not None
            and ensaio.get("bao_label") == "cell-based format"
            and re.search(r"\bin\s+vitro\b", descricao, re.I) is not None
            and re.search(r"\b" + re.escape(termo) + r"\b", descricao, re.I) is not None)


def nome_molecula(molecula):
    preferido = (molecula.get("pref_name") or "").strip()
    codigo = molecula.get("molecule_chembl_id") or ""
    sinonimos = molecula.get("molecule_synonyms")
    if not re.fullmatch(r"CHEMBL\d+", codigo) or not isinstance(sinonimos, list):
        return None
    aliases = [s["molecule_synonym"].strip() for s in sinonimos
               if s.get("syn_type") in coletar_sinonimos.TIPOS
               and isinstance(s.get("molecule_synonym"), str) and s["molecule_synonym"].strip()]
    if preferido and coletar_sinonimos.chave(preferido) in {coletar_sinonimos.chave(n) for n in aliases}:
        nome = preferido
    else:
        nome = aliases[0] if aliases else codigo
    fase = molecula.get("max_phase")
    if fase in (1, 2, 3) and not isinstance(fase, bool):
        fase = f"Fase {int(fase)}"
    elif fase == 4 and molecula.get("first_approval") and not molecula.get("withdrawn_flag"):
        fase = "Aprovado"
    else:
        fase = "Em investigação"
    return {"nome": nome, "nomes": list(dict.fromkeys([nome, codigo, *aliases])),
            "chembl": codigo, "fase": fase}


def ficha(c):
    contexto = f"Encontrado em busca temática de ensaio celular in vitro sobre {c['tema']}."
    observacao = f"O ChEMBL associa este composto ao ensaio celular {c['ensaio']}; a ficha não interpreta os resultados."
    status = (f"{contexto} A fase exibida vem do ChEMBL quando disponível; a fase em investigação não identifica "
              "o estágio máximo. Aprovação depende do país e da indicação. Confirme a identidade e o contexto na fonte.")
    riscos = "Benefícios, eventos adversos, interações e segurança em pessoas não foram avaliados nesta ficha automática."
    return {
        "nome": c["nome"], "termo_en": c["nome"].lower(), "sinonimos": c["nomes"][1:],
        "categoria": "Experimental", "fase": c["fase"], "tipo": "desconhecido",
        "familia": None, "auto": "chembl_lab", "status": status,
        "mecanismo": "Mecanismo não confirmado nesta ficha.",
        "evidencia": f"{observacao} Um ensaio em células não comprova eficácia ou segurança em pessoas.",
        "riscos": riscos,
        "fontes": [f"https://www.ebi.ac.uk/chembl/assay_report_card/{c['ensaio']}/",
                   f"https://www.ebi.ac.uk/chembl/compound_report_card/{c['chembl']}/"],
        "oque": "Composto associado a um ensaio celular no ChEMBL; sua identidade deve ser conferida na fonte.",
        "beneficios": "Benefícios não avaliados automaticamente; consulte o ensaio e a publicação original.",
        "det": {"oque": contexto, "age": ["Mecanismo não confirmado nesta ficha."],
                "hist": "Histórico e situação regulatória não foram confirmados.",
                "estudos": observacao, "evitar": riscos},
    }


def pagina(recurso, parametros, campo):
    dados = coletar_alvos.pedir(coletar_alvos.CH + recurso + ".json?" + urllib.parse.urlencode(parametros))
    if not isinstance(dados.get(campo), list) or not isinstance(dados.get("page_meta"), dict):
        raise ValueError(f"Resposta inválida do ChEMBL para {recurso}")
    return dados[campo], dados["page_meta"]


def buscar_ensaios(estado, validar=ensaio_valido):
    tarefas = list(estado.get("ensaios", []))
    vistos = {t["ensaio"] for t in tarefas}
    offsets = dict(estado.get("offsets", {}))
    por_tema = []
    for tema, termo in TEMAS.items():
        novos = []
        offset = offsets.get(tema, 0)
        ensaios, meta = pagina("assay", {"description__icontains": termo, "limit": 30, "offset": offset}, "assays")
        if meta.get("next") and not ensaios:
            raise ValueError(f"Página vazia com continuação no ChEMBL: {tema}")
        for ensaio in ensaios:
            if validar(ensaio, termo) and ensaio["assay_chembl_id"] not in vistos:
                codigo = ensaio["assay_chembl_id"]
                vistos.add(codigo)
                novos.append({"ensaio": codigo, "tema": tema, "offset": 0,
                              "organismo": ensaio.get("assay_organism")})
        offsets[tema] = offset + len(ensaios) if meta.get("next") else 0
        por_tema.append(novos)
        print(f"{tema}: {len(ensaios)} ensaios examinados", flush=True)
    tarefas.extend(t for grupo in zip_longest(*por_tema) for t in grupo if t is not None)
    return {"offsets": offsets, "ensaios": tarefas, "fila": list(estado.get("fila", []))}


def examinar_atividades(estado, conhecidos):
    tarefas = list(estado["ensaios"])
    fila = list(estado["fila"])
    for _ in range(min(3, len(tarefas))):
        tarefa = tarefas.pop(0)
        atividades, meta = pagina("activity", {
            "assay_chembl_id": tarefa["ensaio"], "limit": 5, "offset": tarefa["offset"],
        }, "activities")
        if meta.get("next") and not atividades:
            raise ValueError(f"Página de atividades vazia com continuação: {tarefa['ensaio']}")
        for atividade in atividades:
            codigo = atividade.get("molecule_chembl_id") or ""
            if not re.fullmatch(r"CHEMBL\d+", codigo) or coletar_sinonimos.chave(codigo) in conhecidos:
                continue
            if atividade.get("assay_chembl_id") != tarefa["ensaio"]:
                raise ValueError("Atividade vinculada a outro ensaio")
            molecula = coletar_alvos.pedir(coletar_alvos.CH + f"molecule/{codigo}.json")
            if molecula.get("molecule_chembl_id") != codigo:
                raise ValueError("Identificador de molécula inconsistente no ChEMBL")
            candidato = nome_molecula(molecula)
            if candidato:
                candidato.update({"ensaio": tarefa["ensaio"], "tema": tarefa["tema"]})
                if tarefa.get("organismo"):
                    candidato["organismo"] = tarefa["organismo"]
                fila.append(candidato)
        if meta.get("next"):
            tarefa["offset"] += len(atividades)
            tarefas.append(tarefa)
    estado["ensaios"] = tarefas
    estado["fila"] = tematica.selecionar(fila, conhecidos)
    return estado


def executar(caminho_estado, validar, construir_ficha, prefixo, limite, simular):
    estado = json.loads(caminho_estado.read_text(encoding="utf-8")) if caminho_estado.exists() else {"offsets": {}, "ensaios": [], "fila": []}
    dados = gerar_fichas.despejar()
    if not dados or not isinstance(dados.get("P"), list):
        raise RuntimeError("Não foi possível carregar o catálogo no navegador; importação cancelada")
    conhecidos = tematica.chaves_catalogo(dados)
    estado["fila"] = tematica.selecionar(estado.get("fila", []), conhecidos)
    if len(estado["fila"]) < limite:
        if len(estado.get("ensaios", [])) < 3:
            estado = buscar_ensaios(estado, validar)
        estado = examinar_atividades(estado, conhecidos)
    escolhidos = estado["fila"][:limite]
    print(f"Candidatos: {len(estado['fila'])}; selecionados: {len(escolhidos)}")
    for c in escolhidos:
        print(f"  {c['nome']} | {c['chembl']} | {c['ensaio']} | {c['tema']}")
    if simular:
        return
    quantidade = tematica.importar([construir_ficha(c) for c in escolhidos], len(dados["P"]), prefixo)
    estado["fila"] = estado["fila"][quantidade:]
    coletar_sinonimos.gravar_atomico(caminho_estado, json.dumps(estado, ensure_ascii=False, indent=2) + "\n")
    print(f"Importados: {quantidade}; pendentes: {len(estado['fila'])}; ensaios pendentes: {len(estado['ensaios'])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=10)
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    executar(ESTADO, ensaio_valido, ficha, "laboratorio", args.limite, args.simular)


if __name__ == "__main__":
    main()
