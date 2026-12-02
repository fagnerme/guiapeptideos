"""Coleta incremental de registros oficiais para formas relacionadas do catálogo."""
import argparse
import csv
import http.client
import json
import os
import pathlib
import re
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

if __package__:
    from . import atualizar
else:
    import atualizar


RAIZ = pathlib.Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "aprovacoes-formas.js"
PREFIXO = "const APROVACOES_FORMAS = "
LIMITE_LOTE = 40
LIMITE_CANADA = 3


def agora():
    return datetime.now(timezone.utc).isoformat()


def ler_constante(arquivo, prefixo):
    texto = arquivo.read_text(encoding="utf-8").strip()
    if not texto.startswith(prefixo) or not texto.endswith(";"):
        raise ValueError(f"Formato inválido em {arquivo}")
    return json.loads(texto[len(prefixo):-1])


def catalogo_formas(arquivo):
    dados = ler_constante(arquivo, "const MEDICAMENTOS = ")
    formas = {}
    aliases = {}
    for item in dados["itens"]:
        if not item.get("g"):
            continue
        codigo = item.get("c")
        if not codigo or codigo in formas:
            raise ValueError(f"Identificador ausente ou repetido para {item.get('e')}")
        nomes = list(dict.fromkeys(x for x in (item.get("e"), item.get("pn")) if x))
        if not nomes or not item.get("e"):
            raise ValueError(f"Nome específico ausente para {codigo}")
        for nome in nomes:
            normalizado = atualizar.normalizar_ingrediente(nome)
            if not normalizado or (normalizado in aliases and aliases[normalizado] != codigo):
                raise ValueError(f"Nome de forma ambíguo: {nome}")
            aliases[normalizado] = codigo
        formas[codigo] = {"nomes": nomes, "ingles": item["e"]}
    return formas


def resultado(situacao, detalhe, registros=None, desde=None, url=None):
    return {
        "situacao": situacao,
        "verificadoEm": agora(),
        "detalhe": detalhe,
        **({"registros": registros[:3]} if registros else {}),
        **({"desde": desde} if desde else {}),
        **({"url": url} if url else {}),
    }


def falha(anterior):
    ultimo = anterior.get("ultimo", anterior) if anterior and anterior.get("situacao") in ("falha", "consulta_parcial") else anterior
    return {"situacao": "falha", "tentadoEm": agora(), **({"ultimo": ultimo} if ultimo else {})}


def registrar(valor, anterior):
    if valor is atualizar.FALHA:
        return falha(anterior)
    if valor["situacao"] == "consulta_parcial" and anterior:
        ultimo = anterior.get("ultimo", anterior) if anterior.get("situacao") in ("falha", "consulta_parcial") else anterior
        valor["ultimo"] = ultimo
    return valor


def expandir_descricoes(dados):
    descricoes = dados.get("detalhes", [])
    if not isinstance(descricoes, list) or not all(isinstance(x, str) for x in descricoes):
        raise ValueError("Descrições regulatórias inválidas")
    for registro in dados["formas"].values():
        for fonte in ("fda", "ema", "anvisa", "canada"):
            item = registro.get(fonte)
            while item:
                indice = item.pop("detalheIndice", None)
                if indice is not None:
                    if not isinstance(indice, int) or indice < 0 or indice >= len(descricoes):
                        raise ValueError("Índice de descrição regulatória inválido")
                    item["detalhe"] = descricoes[indice]
                item = item.get("ultimo")
    dados.pop("detalhes", None)
    return dados


def compactar_descricoes(dados):
    descricoes = []
    indices = {}
    for registro in dados["formas"].values():
        for fonte in ("fda", "ema", "anvisa", "canada"):
            item = registro.get(fonte)
            while item:
                detalhe = item.pop("detalhe", None)
                if detalhe:
                    if detalhe not in indices:
                        indices[detalhe] = len(descricoes)
                        descricoes.append(detalhe)
                    item["detalheIndice"] = indices[detalhe]
                item = item.get("ultimo")
    dados["detalhes"] = descricoes
    return dados


def coletar_fda(forma):
    termo = forma["ingles"]
    q = urllib.parse.quote(termo, safe="")
    dados = atualizar.get(f'https://api.fda.gov/drug/drugsfda.json?search=openfda.generic_name:%22{q}%22&limit=100')
    if dados is atualizar.FALHA:
        return atualizar.FALHA
    detalhe = "Busca por nome exato do ingrediente; não cobre necessariamente produtos registrados pelo ativo-base ou em associação."
    if dados is None:
        return resultado("sem_registro", detalhe)
    if not isinstance(dados, dict) or not isinstance(dados.get("results"), list):
        return atualizar.FALHA
    total = (dados.get("meta") or {}).get("results", {}).get("total")
    if not isinstance(total, int):
        return atualizar.FALHA
    alvo = atualizar.normalizar_ingrediente(termo)
    encontrados, outros, datas = [], False, []
    for item in dados["results"]:
        if not isinstance(item, dict) or not isinstance(item.get("products"), list) or not isinstance(item.get("submissions"), list):
            return atualizar.FALHA
        if not all(isinstance(s, dict) for s in item["submissions"]):
            return atualizar.FALHA
        aprovadas = [s for s in item["submissions"] if s.get("submission_status") == "AP" and s.get("submission_type") == "ORIG"]
        for produto in item["products"]:
            if not isinstance(produto, dict) or not isinstance(produto.get("active_ingredients"), list):
                return atualizar.FALHA
            ingredientes = produto["active_ingredients"]
            if not ingredientes or not all(isinstance(i, dict) and i.get("name") for i in ingredientes):
                outros = True
                continue
            if not any(atualizar.normalizar_ingrediente(i.get("name")) == alvo for i in ingredientes):
                continue
            if len(ingredientes) != 1 or produto.get("marketing_status") not in ("Prescription", "Over-the-counter") or not aprovadas:
                outros = True
                continue
            encontrados.append(" · ".join(str(x) for x in (
                produto.get("brand_name"), produto.get("dosage_form"), produto.get("route"),
                ingredientes[0].get("strength"),
            ) if x))
            for submissao in aprovadas:
                data = submissao.get("submission_status_date", "")
                if re.fullmatch(r"\d{8}", data):
                    datas.append(f"{data[:4]}-{data[4:6]}-{data[6:]}")
    if encontrados:
        if total > len(dados["results"]):
            detalhe += " Resposta limitada; outros produtos podem não ter sido avaliados."
        return resultado("autorizado", detalhe, sorted(set(encontrados)), min(datas) if datas else None)
    if outros or total > len(dados["results"]):
        return resultado("consulta_parcial", detalhe + " Produtos encontrados exigem verificação adicional.")
    return resultado("sem_registro", detalhe)


def indice_ema(base):
    if base is atualizar.FALHA:
        return atualizar.FALHA
    if not isinstance(base, list):
        return atualizar.FALHA
    indice = {}
    for item in base:
        if not isinstance(item, dict):
            return atualizar.FALHA
        if item.get("category") == "Human":
            chave = atualizar.normalizar_ingrediente(item.get("active_substance"))
            indice.setdefault(chave, []).append(item)
    return indice


def coletar_ema(forma, indice):
    if indice is atualizar.FALHA:
        return atualizar.FALHA
    alvo = atualizar.normalizar_ingrediente(forma["ingles"])
    encontrados = indice.get(alvo, [])
    detalhe = "Busca exata no catálogo centralizado da EMA; não cobre todas as autorizações nacionais europeias."
    if not encontrados:
        return resultado("sem_registro", detalhe)
    ativos = [x for x in encontrados if x.get("medicine_status") == "Authorised"]
    if ativos:
        datas = sorted(filter(None, (atualizar.dmy(x.get("marketing_authorisation_date")) for x in ativos)))
        return resultado("autorizado", detalhe, sorted({x.get("name_of_medicine") for x in ativos if x.get("name_of_medicine")}), datas[0] if datas else None)
    if all(x.get("medicine_status") == "Withdrawn" for x in encontrados):
        return resultado("retirado", detalhe, sorted({x.get("name_of_medicine") for x in encontrados if x.get("name_of_medicine")}))
    return resultado("consulta_parcial", detalhe + " Os estados encontrados precisam ser conferidos na fonte.")


def coletar_canada(forma):
    termo = forma["ingles"]
    q = urllib.parse.quote(termo, safe="")
    dados = atualizar.get(f"{atualizar.CANADA_API}activeingredient/?ingredientname={q}&lang=en&type=json")
    if dados is atualizar.FALHA:
        return atualizar.FALHA
    if dados is None:
        dados = []
    if not isinstance(dados, list):
        return atualizar.FALHA
    if not all(isinstance(x, dict) and x.get("drug_code") is not None and x.get("ingredient_name") for x in dados):
        return atualizar.FALHA
    alvo = atualizar.normalizar_ingrediente(termo)
    codigos = sorted({str(x["drug_code"]) for x in dados
                      if x.get("drug_code") is not None and atualizar.normalizar_ingrediente(x.get("ingredient_name")) == alvo})
    detalhe = "Busca por ingrediente exato; associações e produtos registrados pelo ativo-base podem não ser identificados."
    if not codigos:
        return resultado("sem_registro", detalhe)
    ativos, parcial, falhou = [], len(codigos) > LIMITE_CANADA, False
    for codigo in codigos[:LIMITE_CANADA]:
        produto = atualizar.get(f"{atualizar.CANADA_API}drugproduct/?id={codigo}&lang=en&type=json")
        estado = atualizar.get(f"{atualizar.CANADA_API}status/?id={codigo}&lang=en&type=json")
        if not isinstance(produto, dict) or not isinstance(estado, dict):
            parcial = True
            falhou = True
            continue
        if produto.get("class_name") != "Human" or str(produto.get("number_of_ais")) != "1":
            parcial = True
            continue
        if estado.get("status") in ("Approved", "Marketed", "Authorized By Interim Order"):
            ativos.append(" · ".join(str(x) for x in (produto.get("brand_name"), produto.get("drug_identification_number"), estado.get("status")) if x))
        else:
            parcial = True
    if ativos:
        if parcial:
            detalhe += " Apenas parte dos produtos foi verificada."
        return resultado("autorizado", detalhe, sorted(set(ativos)))
    if falhou:
        return atualizar.FALHA
    return resultado("consulta_parcial", detalhe + " Produtos encontrados exigem verificação adicional.")


def coletar_anvisa(formas):
    consultas = [(nome, "", nome) for forma in formas.values() for nome in forma["nomes"]]
    dados = atualizar.coletar_anvisa(consultas, exato=True)
    resultados = {}
    for codigo, forma in formas.items():
        achados = [dados[atualizar.slug(nome)] for nome in forma["nomes"]]
        ativos = [x for x in achados if x["situacao"] == "autorizado"]
        anteriores = [x for x in achados if x["situacao"] == "sem_registro_ativo"]
        situacao = "autorizado" if ativos else "sem_registro_ativo" if anteriores else "sem_registro"
        registros = sorted({f'{r.get("nome", "")} · registro {r.get("registro", "")}' for x in (ativos or anteriores) for r in x.get("registros", [])})
        resultados[codigo] = resultado(situacao, "Busca exata por ingrediente; não associa automaticamente produtos registrados pelo ativo-base ou em combinação.", registros)
    return resultados


def executar(limite, somente=None):
    formas = catalogo_formas(RAIZ / "dados" / "medicamentos.js")
    anterior = ler_constante(SAIDA, PREFIXO) if SAIDA.exists() else {"formas": {}}
    if not isinstance(anterior, dict) or not isinstance(anterior.get("formas"), dict):
        raise ValueError("Arquivo de aprovações das formas inválido")
    expandir_descricoes(anterior)
    resultados = {}
    for codigo, forma in formas.items():
        assinatura = [atualizar.normalizar_ingrediente(x) for x in forma["nomes"]]
        registro = anterior["formas"].get(codigo, {})
        resultados[codigo] = registro if registro.get("nomes") == assinatura else {"nomes": assinatura}
    if somente:
        desconhecidos = set(somente) - set(formas)
        if desconhecidos:
            raise ValueError(f"Formas não encontradas: {', '.join(sorted(desconhecidos))}")
        selecionados = sorted(set(somente))
        lote_bulk = {codigo: formas[codigo] for codigo in selecionados}
    else:
        selecionados = sorted(formas, key=lambda codigo: min(
            (resultados[codigo].get(fonte) or {}).get("tentadoEm")
            or (resultados[codigo].get(fonte) or {}).get("verificadoEm") or ""
            for fonte in ("fda", "canada")))[:limite]
        lote_bulk = formas

    try:
        anvisa = coletar_anvisa(lote_bulk)
    except (OSError, UnicodeError, csv.Error, http.client.HTTPException, ValueError) as erro:
        print(f"Anvisa indisponível: {type(erro).__name__}: {erro}", flush=True)
        anvisa = None
    base_ema = indice_ema(atualizar.ema_base())
    for codigo, forma in lote_bulk.items():
        for fonte, valor in (("anvisa", anvisa.get(codigo) if anvisa is not None else atualizar.FALHA),
                             ("ema", coletar_ema(forma, base_ema))):
            resultados[codigo][fonte] = registrar(valor, resultados[codigo].get(fonte))

    def consultar(codigo):
        return codigo, coletar_fda(formas[codigo]), coletar_canada(formas[codigo])

    with ThreadPoolExecutor(max_workers=4) as executor:
        for codigo, fda, canada in executor.map(consultar, selecionados):
            for fonte, valor in (("fda", fda), ("canada", canada)):
                resultados[codigo][fonte] = registrar(valor, resultados[codigo].get(fonte))
            print(f"Forma consultada: {codigo}", flush=True)

    saida = compactar_descricoes({"geradoEm": agora(), "formas": resultados})
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=SAIDA.parent, delete=False) as arquivo:
            temporario = pathlib.Path(arquivo.name)
            arquivo.write(PREFIXO + json.dumps(saida, ensure_ascii=False, separators=(",", ":")) + ";\n")
        os.replace(temporario, SAIDA)
    finally:
        if temporario and temporario.exists():
            temporario.unlink()
    falhas = sum(1 for registro in resultados.values() for fonte in ("fda", "ema", "anvisa", "canada")
                 if registro.get(fonte, {}).get("situacao") == "falha")
    print(f"{len(formas)} formas; lote FDA/Canadá: {len(selecionados)}; consultas com falha: {falhas}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=LIMITE_LOTE)
    parser.add_argument("--so", nargs="+", metavar="CHEMBL")
    args = parser.parse_args()
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    executar(args.limite, args.so)


if __name__ == "__main__":
    main()
