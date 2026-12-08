"""Gera dados por ficha a partir de resultados estruturados, sem interpretar os estudos."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sugerir_estudos

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "dados" / "resultados-estudos"


def nivel_humano(nct, fonte, desenho, intervencoes, termo):
    inscritos = desenho.get("enrollmentInfo", {})
    if (fonte == f"https://clinicaltrials.gov/study/{nct}"
            and desenho.get("studyType") in ("INTERVENTIONAL", "OBSERVATIONAL")
            and inscritos.get("type") == "ACTUAL"
            and type(inscritos.get("count")) is int and inscritos["count"] > 0
            and sugerir_estudos.intervencao_corresponde(intervencoes, termo)):
        return "humanos"
    return None


def preparar(item, termo=None):
    estudos = []
    for estudo in item["sugestoes"]:
        nct = estudo.get("nct", "")
        if not sugerir_estudos.NCT.fullmatch(nct):
            raise ValueError(f"Identificador de estudo inválido: {nct!r}")
        desenho = estudo.get("desenho", {})
        inscritos = desenho.get("enrollmentInfo", {})
        elegibilidade = estudo.get("elegibilidade", {})
        condicoes = estudo.get("condicoes_originais", [])
        atualizada = estudo.get("atualizado_em")
        nivel = nivel_humano(nct, estudo.get("fonte"), desenho, estudo.get("intervencoes_originais", []), termo)
        tem_populacao = (
            bool(condicoes) and inscritos.get("type") == "ACTUAL"
            and isinstance(inscritos.get("count"), int) and inscritos["count"] > 0
            and bool(elegibilidade.get("sex")) and bool(elegibilidade.get("minimumAge"))
            and bool(atualizada)
        )
        linhas = []
        if tem_populacao:
            linhas.extend([
                "Condições registradas: " + "; ".join(condicoes),
                f'Participantes inscritos: {inscritos["count"]}. Sexo: {elegibilidade["sex"]}; '
                f'idade mínima: {elegibilidade["minimumAge"]}; '
                f'idade máxima: {elegibilidade.get("maximumAge") or "não informada"}.',
            ])
        for medida in estudo.get("desfechos_originais", []):
            campos = ("title", "description", "populationDescription", "timeFrame", "unitOfMeasure", "paramType")
            grupos = medida.get("groups", [])
            if not tem_populacao or not all(medida.get(k) for k in campos) or not grupos or not all(
                g.get("id") and g.get("title") and g.get("description") for g in grupos
            ):
                continue
            linhas.extend([
                f'Desfecho primário: {medida["title"]}. Período: {medida["timeFrame"]}. '
                f'Medida: {medida["paramType"]}; unidade: {medida["unitOfMeasure"]}.',
                "Descrição do desfecho: " + medida["description"],
                "População analisada: " + medida["populationDescription"],
            ])
            for grupo in grupos:
                linhas.append(f'Grupo {grupo["title"]}: {grupo["description"]}')
            linhas.append(medida["texto_sugerido"])
            for classe in medida.get("classes", []):
                denominadores = classe.get("denoms") or medida.get("denoms") or []
                nomes = {g["id"]: g["title"] for g in grupos}
                for denom in denominadores:
                    contagens = [
                        f'{nomes[c["groupId"]]}: {c["value"]}'
                        for c in denom.get("counts", [])
                        if c.get("groupId") in nomes and c.get("value") is not None
                    ]
                    if contagens:
                        linhas.append(
                            f'Denominadores registrados ({classe.get("title") or "grupo"}, '
                            f'{denom.get("units") or "unidade não informada"}): ' + "; ".join(contagens)
                        )
        if not any(linha.startswith("Desfecho primário:") for linha in linhas):
            linhas = ["O registro foi encontrado, mas faltam dados estruturados suficientes para apresentar resultados com contexto. Consulte a fonte."]
        estudos.append({
            "nct": nct, "titulo": estudo.get("titulo_original", ""),
            "atualizado_em": atualizada, "nivel_evidencia": nivel, "linhas": linhas,
            "preservado": False, "consultado_em_registro": item["consultado_em"],
            "contexto_original": {
                "fonte": estudo.get("fonte"),
                "condicoes": condicoes,
                "intervencoes": estudo.get("intervencoes_originais", []),
                "desenho": desenho,
                "elegibilidade": elegibilidade,
                "desfechos_primarios": [
                    {k: v for k, v in medida.items() if k != "texto_sugerido"}
                    for medida in estudo.get("desfechos_originais", [])
                ],
            },
        })
    return {"consultado_em": item["consultado_em"], "estudos": estudos}


def preservar_versoes(anterior, atual):
    historico = anterior.get("historico", [])
    if (not isinstance(historico, list) or any(
        not isinstance(versao, dict) or versao.get("nct") != anterior["nct"] or "historico" in versao
        for versao in historico
    )):
        raise ValueError(f'{anterior["nct"]}: histórico de versões inválido')
    anterior_sem_historico = {k: v for k, v in anterior.items() if k != "historico"}
    metadados = {"consultado_em_registro", "preservado"}
    anterior_comparavel = {k: v for k, v in anterior_sem_historico.items() if k not in metadados}
    atual_comparavel = {k: v for k, v in atual.items() if k not in metadados and k != "historico"}
    versoes = list(historico)
    if anterior_comparavel != atual_comparavel:
        versoes.append(anterior_sem_historico)
    if versoes:
        atual["historico"] = versoes
    return atual


def gerar():
    fila = sugerir_estudos.carregar_fila(sugerir_estudos.SAIDA)
    termos = {sugerir_estudos.A.slug(nome): termo
              for nome, _, termo in sugerir_estudos.A.catalogo_coletavel()}
    PASTA.mkdir(parents=True, exist_ok=True)
    caminho_indice = PASTA / "index.json"
    anterior = json.loads(caminho_indice.read_text(encoding="utf-8")) if caminho_indice.exists() else []
    if not isinstance(anterior, list) or any(
        not isinstance(s, str) or not re.fullmatch(r"[a-z0-9-]+", s) for s in anterior
    ) or len(anterior) != len(set(anterior)):
        raise ValueError("Índice de resultados estruturados inválido")
    novos = {}
    for slug in sorted(set(anterior) | set(fila["itens"])):
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError(f"Identificador de ficha inválido: {slug!r}")
        item = fila["itens"].get(slug)
        anterior_dados = None
        caminho_ficha = PASTA / f"{slug}.json"
        if slug not in anterior and caminho_ficha.exists():
            raise ValueError(f"{slug}: arquivo de resultados existente fora do índice; confira antes de publicar")
        if slug in anterior:
            anterior_dados = json.loads(caminho_ficha.read_text(encoding="utf-8"))
            if (not isinstance(anterior_dados, dict) or not isinstance(anterior_dados.get("consultado_em"), str)
                    or not isinstance(anterior_dados.get("estudos"), list)):
                raise ValueError(f"{slug}: resultados anteriores inválidos")
        if not item and not anterior_dados:
            continue
        dados = preparar(item, termos.get(slug)) if item else {
            "consultado_em": anterior_dados["consultado_em"], "estudos": [],
        }
        por_id = {estudo["nct"]: estudo for estudo in dados["estudos"]}
        ids = set(por_id)
        if len(ids) != len(dados["estudos"]):
            raise ValueError(f"{slug}: identificador novo duplicado")
        if anterior_dados:
            antigos = set()
            for estudo in anterior_dados["estudos"]:
                if (not isinstance(estudo, dict) or not isinstance(estudo.get("nct"), str)
                        or not sugerir_estudos.NCT.fullmatch(estudo["nct"]) or estudo["nct"] in antigos):
                    raise ValueError(f"{slug}: identificador anterior inválido ou duplicado")
                antigos.add(estudo["nct"])
                if estudo["nct"] in ids:
                    preservar_versoes(estudo, por_id[estudo["nct"]])
                    continue
                contexto = estudo.get("contexto_original") or {}
                if (not isinstance(contexto, dict) or not isinstance(contexto.get("desenho", {}), dict)
                        or not isinstance(contexto.get("intervencoes", []), list)):
                    raise ValueError(f"{slug}: contexto anterior inválido")
                preservado = dict(estudo)
                preservado["nivel_evidencia"] = nivel_humano(
                    estudo["nct"], contexto.get("fonte"), contexto.get("desenho", {}),
                    contexto.get("intervencoes", []), termos.get(slug),
                )
                preservado["preservado"] = True
                preservado["consultado_em_registro"] = estudo.get("consultado_em_registro") or anterior_dados["consultado_em"]
                dados["estudos"].append(preservar_versoes(estudo, preservado))
        if not dados["estudos"]:
            continue
        novos[slug] = dados
    for slug, dados in novos.items():
        sugerir_estudos.salvar(PASTA / f"{slug}.json", dados)
    sugerir_estudos.salvar(caminho_indice, list(novos))
    print(f"{len(novos)} fichas com registros de resultados estruturados")


if __name__ == "__main__":
    gerar()
