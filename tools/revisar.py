"""Registra revisões realizadas por profissionais e administra sinais pendentes."""
import argparse
import json
import pathlib
import re
import unicodedata
from datetime import date

raiz = pathlib.Path(__file__).resolve().parent.parent


def ler(nome, var):
    arq = raiz / "dados" / nome
    texto = arq.read_text(encoding="utf-8")
    m = re.search(r"\bconst\s+" + re.escape(var) + r"\s*=\s*(\{.*\})\s*;\s*$", texto, re.S)
    if not m:
        raise ValueError(f"{arq}: declaração {var} inválida")
    dados = json.loads(m.group(1))
    if not isinstance(dados, dict):
        raise ValueError(f"{arq}: {var} deve ser um objeto")
    if var == "REVISAO_PENDENTE" and any(
        not isinstance(sinais, list) or any(not isinstance(sinal, dict) for sinal in sinais)
        for sinais in dados.values()
    ):
        raise ValueError(f"{arq}: formato dos sinais de revisão inválido")
    return dados


def gravar(nome, var, comentario, dados):
    (raiz / "dados" / nome).write_text(
        f"/* {comentario} */\nconst {var} = "
        + json.dumps(dados, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8"
    )


def slugs_catalogo():
    arquivo = raiz / "tools" / "_pep.json"
    bruto = json.loads(arquivo.read_text(encoding="utf-8"))
    itens = bruto["P"] if isinstance(bruto, dict) else bruto
    if not isinstance(itens, list) or not itens:
        raise ValueError(f"{arquivo}: catálogo vazio ou inválido; execute o build")

    def slug(nome):
        nome = unicodedata.normalize("NFD", nome.lower())
        nome = "".join(c for c in nome if unicodedata.category(c) != "Mn")
        return re.sub(r"[^a-z0-9]+", "-", nome).strip("-")

    return {slug(item["nome"]) for item in itens}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slugs", nargs="*", help="Identificadores das fichas revisadas")
    parser.add_argument("--por", help="Nome e registro do profissional que realizou a revisão")
    parser.add_argument("--status", action="store_true", help="Mostra as revisões e sinais pendentes")
    parser.add_argument("--todos", action="store_true", help="Seleciona todo o catálogo do último build")
    parser.add_argument("--confirmar-todos", action="store_true", help="Confirma que todas as fichas foram revisadas")
    parser.add_argument("--limpar-sinais", action="store_true", help="Limpa sinais sem registrar revisão")
    args = parser.parse_args(argv)

    rev = ler("revisoes.js", "REVISOES")
    pend = ler("revisao-pendente.js", "REVISAO_PENDENTE")
    if args.status:
        if args.slugs or args.todos or args.por or args.limpar_sinais or args.confirmar_todos:
            parser.error("--status não pode ser combinado com alterações")
        print(f"{len(rev)} fichas com revisao humana registrada; {len(pend)} com sinais pendentes.")
        for s, sinais in pend.items():
            print(f" - {s}: {len(sinais)} sinal(is)")
        return
    if args.todos and (args.slugs or not args.confirmar_todos):
        parser.error("--todos exige --confirmar-todos e não pode ser combinado com slugs")
    if args.confirmar_todos and not args.todos:
        parser.error("--confirmar-todos exige --todos")
    if args.limpar_sinais and args.por:
        parser.error("--por não pode ser usado com --limpar-sinais")
    if not args.limpar_sinais and not (args.por and args.por.strip()):
        parser.error("Informe quem realizou a revisão com --por \"Nome, registro profissional\"")
    if not args.todos and not args.slugs:
        parser.error("Informe ao menos uma ficha")

    catalogo = slugs_catalogo()
    slugs = sorted(catalogo if args.todos else set(args.slugs))
    invalidos = set(slugs) - catalogo - (set(pend) if args.limpar_sinais else set())
    if invalidos:
        parser.error("Fichas não encontradas no catálogo do último build: " + ", ".join(sorted(invalidos)))
    if not args.limpar_sinais:
        for s in slugs:
            rev[s] = {"por": args.por.strip(), "data": date.today().isoformat()}
    for s in slugs:
        pend.pop(s, None)
    if not args.limpar_sinais:
        gravar("revisoes.js", "REVISOES", "Revisao humana por profissional de saude (tools/revisar.py). Vazio = ainda nao revisado.", rev)
    gravar("revisao-pendente.js", "REVISAO_PENDENTE", "Sinais nas fontes que pedem revisao humana do texto (tools/atualizar.py).", pend)
    print(f"{len(slugs)} ficha(s) atualizada(s).")


if __name__ == "__main__":
    main()
