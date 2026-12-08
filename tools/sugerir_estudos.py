"""Organiza resultados registrados no ClinicalTrials.gov, sem interpretar eficácia ou segurança."""
import argparse
import json
import os
import pathlib
import re
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import atualizar as A

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ESTUDOS = RAIZ / "dados" / "estudos"
SAIDA = RAIZ / "tools" / "novos" / "sugestoes-estudos.json"
NCT = re.compile(r"NCT\d{8}\Z")


def sintetizar(medida):
    grupos = {g["id"]: g.get("title", g["id"]) for g in medida["groups"]}
    linhas = []
    for classe in medida["classes"]:
        for categoria in classe.get("categories", []):
            valores = [
                f'{grupos[m["groupId"]]}: {m["value"]}'
                for m in categoria.get("measurements", []) if m.get("value") is not None
            ]
            if valores:
                contexto = " / ".join(x for x in (classe.get("title"), categoria.get("title")) if x)
                linhas.append((f"{contexto}: " if contexto else "") + "; ".join(valores))
    if not linhas:
        return ""
    return (
        f'Desfecho primário: {medida.get("title", "não informado")}; '
        f'período: {medida.get("timeFrame", "não informado")}; '
        f'medida: {medida.get("paramType", "não informada")}; '
        f'unidade: {medida.get("unitOfMeasure", "não informada")}. '
        + " | ".join(linhas)
    )


def intervencao_corresponde(intervencoes, termo):
    alvo = A.normalizar_ingrediente(termo)
    return bool(alvo) and any(
        i.get("type") == "DRUG" and alvo in {
            A.normalizar_ingrediente(nome) for nome in [i.get("name", ""), *(i.get("otherNames") or [])]
        }
        for i in intervencoes
    )


def resultado(estudo, nct, termo):
    """Organiza dados registrados sem interpretar eficácia ou atribuir resultados a uma substância."""
    if not isinstance(estudo, dict):
        raise ValueError(f"{nct}: resposta inválida do ClinicalTrials.gov")
    protocolo = estudo.get("protocolSection")
    if not isinstance(protocolo, dict) or protocolo.get("identificationModule", {}).get("nctId") != nct:
        raise ValueError(f"{nct}: identificação da resposta não corresponde ao estudo solicitado")
    intervencoes = protocolo.get("armsInterventionsModule", {}).get("interventions", [])
    if not intervencao_corresponde(intervencoes, termo):
        return None
    resultados = estudo.get("resultsSection")
    if resultados is None:
        return None
    if not isinstance(resultados, dict):
        raise ValueError(f"{nct}: resultados em formato inválido")
    medidas = resultados.get("outcomeMeasuresModule", {}).get("outcomeMeasures", [])
    if not isinstance(medidas, list):
        raise ValueError(f"{nct}: lista de desfechos inválida")
    desfechos = []
    for medida in medidas:
        if medida.get("type") != "PRIMARY" or medida.get("reportingStatus") not in (None, "POSTED"):
            continue
        grupos = medida.get("groups", [])
        classes = medida.get("classes", [])
        if not grupos or not classes:
            continue
        ids = {grupo.get("id") for grupo in grupos}
        if any(m.get("groupId") not in ids for classe in classes for categoria in classe.get("categories", [])
               for m in categoria.get("measurements", [])):
            raise ValueError(f"{nct}: resultado associado a grupo desconhecido")
        texto = sintetizar(medida)
        if not texto:
            continue
        desfecho = {k: medida[k] for k in (
            "title", "description", "populationDescription", "timeFrame", "unitOfMeasure",
            "paramType", "dispersionType", "groups", "denoms", "classes", "analyses"
        ) if k in medida}
        desfecho["texto_sugerido"] = texto
        desfechos.append(desfecho)
    if not desfechos:
        return None
    identificacao = protocolo["identificationModule"]
    status = protocolo.get("statusModule", {})
    desenho = protocolo.get("designModule", {})
    return {
        "fonte": f"https://clinicaltrials.gov/study/{nct}",
        "nct": nct,
        "titulo_original": identificacao.get("briefTitle", ""),
        "condicoes_originais": protocolo.get("conditionsModule", {}).get("conditions", []),
        "desenho": desenho,
        "elegibilidade": protocolo.get("eligibilityModule", {}),
        "intervencoes_originais": intervencoes,
        "atualizado_em": status.get("lastUpdatePostDateStruct", {}).get("date"),
        "texto_sugerido": (
            f"No estudo {nct}, os resultados registrados para os desfechos primários "
            "estão organizados abaixo por grupo e período. Confira população, intervenções, "
            "análises e limitações na fonte antes de redigir qualquer conclusão."
        ),
        "desfechos_originais": desfechos,
    }


def carregar_fila(caminho):
    if not caminho.exists():
        return {"versao": 1, "itens": {}}
    fila = json.loads(caminho.read_text(encoding="utf-8"))
    if not isinstance(fila, dict) or fila.get("versao") != 1 or not isinstance(fila.get("itens"), dict):
        raise ValueError(f"{caminho}: fila de sugestões inválida")
    if any(not isinstance(item, dict) or not isinstance(item.get("consultado_em"), str)
           or not isinstance(item.get("sugestoes"), list) for item in fila["itens"].values()):
        raise ValueError(f"{caminho}: itens da fila de sugestões inválidos")
    return fila


def salvar(caminho, fila):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    arquivo = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=caminho.parent, delete=False) as f:
            arquivo = f.name
            json.dump(fila, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(arquivo, caminho)
    finally:
        if arquivo and os.path.exists(arquivo):
            os.unlink(arquivo)


def executar(limite, so=None):
    catalogo = {A.slug(nome): (nome, termo) for nome, _, termo in A.catalogo_coletavel()}
    indice = json.loads((ESTUDOS / "index.json").read_text(encoding="utf-8"))
    if not isinstance(indice, list) or any(not isinstance(s, str) or not re.fullmatch(r"[a-z0-9-]+", s) for s in indice):
        raise ValueError("Índice de estudos inválido")
    fila = carregar_fila(SAIDA)
    candidatos = set(indice) & set(catalogo)
    if so:
        desconhecidos = set(so) - candidatos
        if desconhecidos:
            raise ValueError("Sem estudos no índice para: " + ", ".join(sorted(desconhecidos)))
        candidatos &= set(so)
    dados = (RAIZ / "dados" / "data.js").read_text(encoding="utf-8")
    metabolismo = {A.slug(n) for n in re.findall(r'^P\("([^"]+)",\s*"Metabolismo"', dados, re.M)}
    metabolismo.update(("semaglutida", "tirzepatida", "liraglutida"))
    ordem = sorted(candidatos, key=lambda s: (
        fila["itens"].get(s, {}).get("consultado_em", ""), s not in metabolismo, s
    ))
    for slug in ordem[:limite]:
        nome, termo = catalogo[slug]
        estudos = json.loads((ESTUDOS / f"{slug}.json").read_text(encoding="utf-8"))
        if not isinstance(estudos, list):
            raise ValueError(f"{slug}: lista de estudos inválida")
        sugestoes = []
        for item in estudos:
            nct = item.get("nct")
            if not isinstance(nct, str) or not NCT.fullmatch(nct):
                raise ValueError(f"{slug}: identificador de estudo inválido")
            registro = A.get(f"https://clinicaltrials.gov/api/v2/studies/{nct}")
            if not isinstance(registro, dict):
                raise RuntimeError(f"{slug}: falha ao consultar {nct}; fila anterior preservada")
            sugestao = resultado(registro, nct, termo)
            if sugestao:
                sugestoes.append(sugestao)
        fila["itens"][slug] = {
            "nome": nome, "consultado_em": datetime.now(timezone.utc).isoformat(),
            "sugestoes": sugestoes,
        }
        salvar(SAIDA, fila)
        print(f"{slug}: {len(sugestoes)} estudo(s) com resultados estruturados", flush=True)
    print(f"Processadas {min(limite, len(ordem))} fichas; execute o build para gerar as páginas.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=20, help="Máximo de fichas por execução")
    parser.add_argument("--so", nargs="+", help="Restringe a fichas com estudos no índice")
    parser.add_argument("--mostrar", metavar="SLUG", help="Mostra sugestões já coletadas, sem consultar ou alterar dados")
    parser.add_argument("--listar", action="store_true", help="Lista fichas com sugestões para consultar")
    args = parser.parse_args()
    if args.listar:
        if args.mostrar or args.so or args.limite != 20:
            parser.error("--listar não pode ser combinado com outros argumentos")
        itens = carregar_fila(SAIDA)["itens"]
        for slug, item in sorted(itens.items()):
            if item["sugestoes"]:
                print(f'{slug}: {item["nome"]} — {len(item["sugestoes"])} estudo(s)')
        print(f'{len(itens)} ficha(s) consultada(s); os resultados não têm revisão profissional.')
        return
    if args.mostrar:
        if args.so or args.limite != 20:
            parser.error("--mostrar não pode ser combinado com --so ou --limite")
        item = carregar_fila(SAIDA)["itens"].get(args.mostrar)
        if item is None:
            parser.error("Ficha sem consulta na fila de sugestões")
        print(f'{item["nome"]} — consulta: {item["consultado_em"]}')
        if not item["sugestoes"]:
            print("Nenhum resultado estruturado elegível foi encontrado nos estudos consultados.")
        for sugestao in item["sugestoes"]:
            print(f'\n{sugestao["nct"]}: {sugestao["titulo_original"]}\n{sugestao["fonte"]}')
            print(sugestao["texto_sugerido"])
            for desfecho in sugestao["desfechos_originais"]:
                print(desfecho["texto_sugerido"])
        return
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    executar(args.limite, args.so)


if __name__ == "__main__":
    main()
