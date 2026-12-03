"""Gera dados por ficha a partir de resultados estruturados, sem interpretar os estudos."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sugerir_estudos

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "dados" / "resultados-estudos"


def preparar(item):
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
            "atualizado_em": atualizada, "linhas": linhas,
        })
    return {"consultado_em": item["consultado_em"], "estudos": estudos}


def gerar():
    fila = sugerir_estudos.carregar_fila(sugerir_estudos.SAIDA)
    PASTA.mkdir(parents=True, exist_ok=True)
    caminho_indice = PASTA / "index.json"
    anterior = json.loads(caminho_indice.read_text(encoding="utf-8")) if caminho_indice.exists() else []
    if not isinstance(anterior, list) or any(
        not isinstance(s, str) or not re.fullmatch(r"[a-z0-9-]+", s) for s in anterior
    ):
        raise ValueError("Índice de resultados estruturados inválido")
    novos = []
    for slug, item in sorted(fila["itens"].items()):
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError(f"Identificador de ficha inválido: {slug!r}")
        if not item["sugestoes"]:
            continue
        dados = preparar(item)
        sugerir_estudos.salvar(PASTA / f"{slug}.json", dados)
        novos.append(slug)
    sugerir_estudos.salvar(caminho_indice, novos)
    for slug in set(anterior) - set(novos):
        (PASTA / f"{slug}.json").unlink(missing_ok=True)
    print(f"{len(novos)} fichas com registros de resultados estruturados")


if __name__ == "__main__":
    gerar()
