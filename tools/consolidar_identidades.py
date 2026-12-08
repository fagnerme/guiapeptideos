"""Consolida logicamente identidades provenientes do mesmo registro ChEMBL."""
import argparse
import hashlib
import json
import os
import re
import runpy
import stat
import tempfile
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from . import mesclar_novos
else:
    import mesclar_novos

RAIZ = Path(__file__).resolve().parent.parent
CORE = RAIZ / "js" / "core.js"
MARCADOR = re.compile(rb"(?m)^const IDENTIDADES_AUTO = (\[[^\r\n]*\]);\r?$")
CODIGO = re.compile(r"\bCHEMBL\d+\b")
TIPOS_OFICIAIS = {"INN", "INN_SPANISH", "INN_FRENCH", "USAN", "BAN"}
FORMAS = re.compile(
    r"\b(acetate|acetato|sulfate|sulfato|chloride|cloridrato|hydrochloride|mesylate|"
    r"triflutate|diethylamine|sodium|potassium|zinc|suspension|susp|isophane|protamine|"
    r"recombinant|human|ovine|porcine|activated|injectable|injection)\b", re.I
)


def ids_chembl(fontes):
    return set(CODIGO.findall(" ".join(fontes or [])))


def nome_exato(nome):
    return " ".join(unicodedata.normalize("NFKC", nome).casefold().split())


def candidatos_historicos(pasta):
    por_nome = {}
    for arquivo in sorted(pasta.glob("novos_*.py")):
        for item in runpy.run_path(str(arquivo))["NOVOS"]:
            if item.get("auto") is True:
                ids = ids_chembl(item.get("fontes"))
                if len(ids) == 1:
                    por_nome.setdefault(item["nome"], set()).update(ids)
    return por_nome


def selecionar_pares(dados, medicamentos, historicos):
    por_nome = {}
    por_slug = {}
    for item in dados["P"]:
        por_nome.setdefault(item["nome"], []).append(item)
        por_slug.setdefault(mesclar_novos.slug(item["nome"]), []).append(item)
    editoriais = {}
    for nome, ids in historicos.items():
        itens = por_nome.get(nome, [])
        if len(itens) != 1 or len(ids) != 1:
            continue
        item = itens[0]
        codigo = next(iter(ids))
        if (item.get("_med") or item.get("_forma") or item.get("_coletaAmbigua")
                or item.get("_desambiguacao") or item.get("combo")
                or (item.get("_identidadeConfirmada") and not item.get("_identidadeAuto"))
                or ids_chembl(item.get("fontes")) != {codigo}
                or len(por_slug[mesclar_novos.slug(nome)]) != 1):
            continue
        editoriais.setdefault(codigo, []).append(item)
    por_codigo = {}
    for med in medicamentos:
        codigo = med.get("c")
        if not isinstance(codigo, str) or not re.fullmatch(r"CHEMBL\d+", codigo):
            raise ValueError(f"Identificador de medicamento inválido: {codigo!r}")
        por_codigo.setdefault(codigo, []).append(med)
    pares = {}
    for codigo, itens in editoriais.items():
        meds = por_codigo.get(codigo, [])
        if len(itens) != 1 or len(meds) != 1:
            continue
        med = meds[0]
        nome = med.get("n")
        nomes = por_nome.get(nome, [])
        if (not isinstance(nome, str) or not isinstance(med.get("e"), str) or not med["e"].strip()
                or not med.get("b") or FORMAS.search(" ".join((nome, med["e"], itens[0]["nome"])))
                or med.get("g") or med.get("f") or len(nomes) != 1):
            continue
        item = nomes[0]
        s = mesclar_novos.slug(nome)
        principal = mesclar_novos.slug(itens[0]["nome"])
        if (s == principal or len(por_slug[s]) != 1 or item.get("_med") != "biologico"
                or item.get("_forma") or item.get("_coletaAmbigua") or item.get("_desambiguacao")
                or item.get("combo") or ids_chembl(item.get("fontes")) != {codigo}
                or (item.get("_identidadeConfirmada") and not item.get("_identidadeAuto"))):
            continue
        pares[codigo] = {"principal": principal, "membros": [principal, s],
                         "nome_fonte": med["e"], "nomes": [itens[0]["nome"], nome]}
    return pares


def consultar_chembl(codigo):
    url = f"https://www.ebi.ac.uk/chembl/api/data/molecule/{codigo}.json"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "guia-peptideos (educativo)"})
    with urllib.request.urlopen(req, timeout=60) as resposta:
        bruto = resposta.read()
    return json.loads(bruto), hashlib.sha256(bruto).hexdigest()


def confirmar_pares(pares, consultar):
    def verificar(item):
        codigo, par = item
        mol, resumo = consultar(codigo)
        if not isinstance(mol, dict) or mol.get("molecule_chembl_id") != codigo:
            raise ValueError(f"Resposta ChEMBL incompatível: {codigo}")
        if mol.get("molecule_type") != "Protein":
            return None
        hierarquia = mol.get("molecule_hierarchy")
        sinonimos = mol.get("molecule_synonyms")
        if not isinstance(hierarquia, dict) or not isinstance(sinonimos, list):
            raise ValueError(f"Resposta ChEMBL incompleta: {codigo}")
        if any(hierarquia.get(k) != codigo for k in ("molecule_chembl_id", "parent_chembl_id", "active_chembl_id")):
            return None
        oficiais = {nome_exato(s["molecule_synonym"]) for s in sinonimos
                    if isinstance(s, dict) and s.get("syn_type") in TIPOS_OFICIAIS
                    and isinstance(s.get("molecule_synonym"), str)}
        if nome_exato(par["nome_fonte"]) not in oficiais:
            return None
        return {**par, "chembl": codigo, "sha256_resposta": resumo,
                "verificado_em": datetime.now(timezone.utc).isoformat()}
    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(verificar, sorted(pares.items())))
    grupos = [g for g in resultados if g is not None]
    envolvidos = [m for grupo in grupos for m in grupo["membros"]]
    if len(envolvidos) != len(set(envolvidos)):
        raise ValueError("Identidades automáticas compartilham um registro; nenhuma alteração aplicada.")
    return grupos


def escrever_grupos(caminho, grupos):
    anterior = caminho.read_bytes()
    achados = list(MARCADOR.finditer(anterior))
    if len(achados) != 1:
        raise ValueError("Marcador único de identidades automáticas não encontrado.")
    conteudo = json.dumps(grupos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    inicio, fim = achados[0].span(1)
    novo = anterior[:inicio] + conteudo + anterior[fim:]
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(dir=caminho.parent, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(novo)
        os.chmod(temporario, stat.S_IMODE(caminho.stat().st_mode))
        if caminho.read_bytes() != anterior:
            raise RuntimeError("O arquivo mudou durante a consolidação; nenhuma alteração aplicada.")
        os.replace(temporario, caminho)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desativar", action="store_true", help="Desativa as identidades automáticas sem remover dados.")
    args = parser.parse_args()
    if args.desativar:
        escrever_grupos(CORE, [])
        print("Identidades automáticas desativadas; regenere as fichas e a API.")
        return
    dados = mesclar_novos.carregar_catalogo_atual()
    texto = (RAIZ / "dados" / "medicamentos.js").read_text(encoding="utf-8")
    medicamentos = json.loads(texto[texto.index("{"):texto.rindex("}") + 1])["itens"]
    pares = selecionar_pares(dados, medicamentos, candidatos_historicos(RAIZ / "tools" / "novos"))
    grupos = confirmar_pares(pares, consultar_chembl)
    escrever_grupos(CORE, grupos)
    print(f"Identidades automáticas: {len(grupos)} de {len(pares)} pares candidatos; registros originais preservados.")


if __name__ == "__main__":
    main()
