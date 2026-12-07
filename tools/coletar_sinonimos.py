"""Coleta nomes alternativos do ChEMBL para fichas existentes, sem associar identidades ambiguas."""
import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atualizar
import coletar_alvos

RAIZ = Path(__file__).resolve().parent.parent
ESTADO = RAIZ / "dados" / "sinonimos-chembl.json"
EXTRA = RAIZ / "dados" / "data-extra.js"
INICIO = "/* sinonimos-chembl:inicio */"
FIM = "/* sinonimos-chembl:fim */"
TIPOS = {"INN", "INN_SPANISH", "USAN", "JAN", "RESEARCH_CODE"}


def chave(nome):
    s = unicodedata.normalize("NFD", nome.casefold())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)))


def consulta(item):
    nome, _, termo = item
    if "/" in nome or not termo or len(chave(termo)) < 4:
        return {"situacao": "ambiguo", "motivo": "nome composto ou termo insuficiente"}
    if "(" in nome and termo == re.sub(r"\s*\(.*\)", "", nome):
        return {"situacao": "ambiguo", "motivo": "termo derivado de nome com qualificacao"}
    url = coletar_alvos.CH + "molecule.json?" + urllib.parse.urlencode({
        "limit": 2, "molecule_synonyms__molecule_synonym__iexact": termo,
    })
    dados = coletar_alvos.pedir(url)
    if not isinstance(dados.get("molecules"), list) or not isinstance(dados.get("page_meta"), dict):
        raise ValueError("Resposta ChEMBL sem moléculas ou metadados")
    total = dados["page_meta"].get("total_count")
    if not isinstance(total, int) or total < 0:
        raise ValueError("Resposta ChEMBL sem contagem válida")
    if total == 0:
        return {"situacao": "sem_resultado"}
    if total != 1 or len(dados["molecules"]) != 1:
        return {"situacao": "ambiguo", "motivo": "termo associado a múltiplos registros"}
    molecula = dados["molecules"][0]
    codigo = molecula.get("molecule_chembl_id")
    sinonimos = molecula.get("molecule_synonyms")
    if not codigo or not isinstance(sinonimos, list):
        raise ValueError("Registro ChEMBL sem identificador ou lista de sinônimos")
    nomes = sorted({s["molecule_synonym"].strip() for s in sinonimos
                    if s.get("syn_type") in TIPOS and isinstance(s.get("molecule_synonym"), str)
                    and s["molecule_synonym"].strip()})
    return {"situacao": "encontrado", "chembl": codigo, "sinonimos": nomes}


def publicaveis(itens, registros, aliases_anteriores=None):
    nomes = {}
    ativos = set()
    consultas = {}
    for nome, _, termo in itens:
        s = atualizar.slug(nome)
        ativos.add(s)
        consultas[s] = chave(termo) if termo else ""
        for n in (nome, termo):
            if n:
                nomes.setdefault(chave(n), set()).add(s)
    for s, aliases in (aliases_anteriores or {}).items():
        if s in ativos:
            for n in aliases:
                nomes.setdefault(chave(n), set()).add(s)
    por_codigo = {}
    por_alias = {}
    for s, registro in registros.items():
        if s not in ativos or registro.get("situacao") != "encontrado":
            continue
        por_codigo.setdefault(registro["chembl"], set()).add(s)
        for n in registro["sinonimos"]:
            por_alias.setdefault(chave(n), set()).add(s)
    resultado = {}
    for s, registro in registros.items():
        if (s not in ativos or registro.get("situacao") != "encontrado"
                or len(por_codigo[registro["chembl"]]) != 1
                or nomes.get(consultas[s], set()) != {s}):
            continue
        validos = [n for n in registro["sinonimos"]
                   if chave(n) and por_alias[chave(n)] == {s}
                   and not (nomes.get(chave(n), set()) - {s})]
        if validos:
            resultado[s] = validos
    return resultado


def precisa_consulta(registro, agora):
    if not registro:
        return True
    try:
        data = datetime.fromisoformat(registro["tentadoEm"])
        if data.tzinfo is None:
            return True
        return agora - data >= timedelta(days=90)
    except (KeyError, TypeError, ValueError):
        return True


def gravar_atomico(caminho, texto):
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=caminho.parent,
                                         prefix=".tmp-sinonimos-", delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(texto)
        os.replace(temporario, caminho)
    finally:
        if temporario and temporario.exists():
            temporario.unlink()


def publicar(registros, itens):
    texto = EXTRA.read_text(encoding="utf-8")
    if (INICIO in texto) != (FIM in texto):
        raise ValueError("Marcadores de sinônimos inconsistentes em data-extra.js")
    if INICIO in texto:
        antes, restante = texto.split(INICIO, 1)
        _, depois = restante.split(FIM, 1)
    else:
        antes, depois = texto.rstrip() + "\n", "\n"
    anteriores = {}
    for trecho in re.findall(r"Object\.assign\(SINONIMOS_AUTO,\s*(\{[^\n]*\})\);", antes + depois):
        anteriores.update(json.loads(trecho))
    publicados = publicaveis(itens, registros, anteriores)
    for s, aliases in publicados.items():
        publicados[s] = list(dict.fromkeys([*anteriores.get(s, []), *aliases]))
    bloco = INICIO + "\nObject.assign(SINONIMOS_AUTO, " + json.dumps(
        publicados, ensure_ascii=False, sort_keys=True
    ) + ");\n" + FIM
    texto = (antes + depois).rstrip() + "\n" + bloco + "\n"
    gravar_atomico(EXTRA, texto)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=100)
    parser.add_argument("--so", action="append", default=[], metavar="SLUG")
    parser.add_argument("--reconsultar", action="store_true")
    args = parser.parse_args()
    if args.limite < 1:
        parser.error("--limite deve ser positivo")
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {"itens": {}}
    registros = estado["itens"]
    catalogo = atualizar.catalogo()
    coletaveis = atualizar.catalogo_coletavel()
    conhecidos = {atualizar.slug(i[0]) for i in coletaveis}
    desconhecidos = set(args.so) - conhecidos
    if desconhecidos:
        parser.error("identificadores desconhecidos ou ambíguos: " + ", ".join(sorted(desconhecidos)))
    agora = datetime.now(timezone.utc)
    pendentes = [i for i in coletaveis if (not args.so or atualizar.slug(i[0]) in args.so)
                 and (args.reconsultar or precisa_consulta(registros.get(atualizar.slug(i[0])), agora))]
    pendentes.sort(key=lambda i: atualizar.slug(i[0]) in registros)
    falhas = consecutivas = tentativas = 0
    for item in pendentes[:args.limite]:
        s = atualizar.slug(item[0])
        tentativas += 1
        try:
            resultado = consulta(item)
        except (RuntimeError, ValueError) as erro:
            falhas += 1
            consecutivas += 1
            print(f"::warning::Sinônimos de {item[0]} não foram atualizados: {erro}", flush=True)
            if consecutivas >= 3:
                print("::warning::Coleta interrompida após três falhas consecutivas; pendências serão retomadas.", flush=True)
                break
            continue
        consecutivas = 0
        resultado["tentadoEm"] = datetime.now(timezone.utc).isoformat()
        registros[s] = resultado
        print(f"{s}: {resultado['situacao']}", flush=True)
    gravar_atomico(ESTADO, json.dumps(estado, ensure_ascii=False, indent=2) + "\n")
    publicar(registros, catalogo)
    print(f"Consultados: {tentativas}; falhas: {falhas}")


if __name__ == "__main__":
    main()
