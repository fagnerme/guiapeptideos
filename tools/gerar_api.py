"""Gera o catálogo JSON estático da API v1 a partir dos dados públicos do guia."""
import json
import pathlib
import re
import sys
from urllib.parse import quote

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from atualizar import catalogo, slug

CACHE = RAIZ / "tools" / "_pep.json"
LIVE = RAIZ / "dados" / "live-data.json"
SAIDA = RAIZ / "api" / "v1" / "catalog.json"
RESULTADOS = RAIZ / "dados" / "resultados-estudos"

FONTES = {
    "fda": {
        "nome": "U.S. Food and Drug Administration (FDA)",
        "url": "https://www.fda.gov/",
    },
    "ema": {
        "nome": "European Medicines Agency (EMA)",
        "url": "https://www.ema.europa.eu/en/medicines",
    },
    "anvisa": {
        "nome": "Agência Nacional de Vigilância Sanitária (Anvisa)",
        "url": "https://consultas.anvisa.gov.br/#/medicamentos/",
    },
    "healthCanada": {
        "nome": "Health Canada",
        "url": "https://health-products.canada.ca/dpd-bdpp/index-eng.jsp",
    },
    "clinicalTrials": {
        "nome": "ClinicalTrials.gov",
        "url": "https://clinicaltrials.gov/",
    },
    "pubmed": {
        "nome": "PubMed",
        "url": "https://pubmed.ncbi.nlm.nih.gov/",
    },
}


def _consulta(item, fonte, ultima_verificada=None):
    estados = item.get("fontesStatus", {})
    estado = estados.get(fonte) if isinstance(estados, dict) else None
    if estado:
        return {
            "status": estado.get("status", "desconhecido"),
            "attemptedAt": estado.get("tentadoEm"),
            "lastCompleteAt": estado.get("ultimaConsultaCompletaEm"),
            "unansweredQueries": estado.get("consultasSemResposta", []),
        }
    return {
        "status": "legacy_untracked",
        "attemptedAt": None,
        "lastCompleteAt": ultima_verificada,
        "unansweredQueries": [],
    }


def _registro(item, chave, nome, url, estado=None, verificado=None, dados=None):
    return {
        "source": nome,
        "url": url,
        "result": estado,
        "verifiedAt": verificado,
        "data": dados,
        "collection": _consulta(item, chave, verificado),
    }


def carregar_resultados(pasta):
    indice = json.loads((pasta / "index.json").read_text(encoding="utf-8"))
    if not isinstance(indice, list) or any(not isinstance(s, str) or not re.fullmatch(r"[a-z0-9-]+", s) for s in indice) or len(indice) != len(set(indice)):
        raise ValueError("Índice de resultados estruturados inválido")
    resultados = {}
    for s in indice:
        dados = json.loads((pasta / f"{s}.json").read_text(encoding="utf-8"))
        if not isinstance(dados, dict) or not isinstance(dados.get("consultado_em"), str) or not isinstance(dados.get("estudos"), list):
            raise ValueError(f"{s}: resultados estruturados inválidos")
        estudos = []
        for estudo in dados["estudos"]:
            contexto = estudo.get("contexto_original") if isinstance(estudo, dict) else None
            if (not isinstance(estudo, dict) or not isinstance(estudo.get("nct"), str)
                    or not re.fullmatch(r"NCT\d{8}", estudo["nct"])
                    or estudo.get("nivel_evidencia") not in (None, "humanos")
                    or not isinstance(estudo.get("preservado", False), bool)
                    or (estudo.get("consultado_em_registro") is not None
                        and not isinstance(estudo["consultado_em_registro"], str))
                    or not isinstance(estudo.get("titulo"), str)
                    or (estudo.get("atualizado_em") is not None and not isinstance(estudo["atualizado_em"], str))
                    or not isinstance(estudo.get("linhas"), list)
                    or any(not isinstance(linha, str) for linha in estudo["linhas"])
                    or not isinstance(estudo.get("historico", []), list)
                    or any(not isinstance(v, dict) or v.get("nct") != estudo["nct"] or "historico" in v
                           for v in estudo.get("historico", []))
                    or (contexto is not None and (
                        not isinstance(contexto, dict)
                        or not isinstance(contexto.get("condicoes"), list)
                        or any(not isinstance(c, str) for c in contexto["condicoes"])
                        or not isinstance(contexto.get("intervencoes"), list)
                        or any(not isinstance(i, dict) for i in contexto["intervencoes"])
                        or not isinstance(contexto.get("desenho"), dict)
                        or not isinstance(contexto.get("elegibilidade"), dict)
                        or not isinstance(contexto.get("desfechos_primarios"), list)
                        or any(not isinstance(d, dict) for d in contexto["desfechos_primarios"])
                        or (contexto.get("fonte") is not None and not isinstance(contexto["fonte"], str))))):
                raise ValueError(f"{s}: estudo estruturado inválido")
            estudos.append({
                "id": estudo["nct"],
                "source": "https://clinicaltrials.gov/study/" + estudo["nct"],
                "title": estudo["titulo"],
                "registryUpdatedAt": estudo.get("atualizado_em"),
                "level": estudo.get("nivel_evidencia"),
                "preserved": estudo.get("preservado", False),
                "studyQueriedAt": estudo.get("consultado_em_registro"),
                "previousVersions": estudo.get("historico", []),
                "context": estudo["linhas"],
                "studyContext": None if contexto is None else {
                    "originalSource": contexto.get("fonte"),
                    "conditions": contexto["condicoes"],
                    "interventions": contexto["intervencoes"],
                    "design": contexto["desenho"],
                    "eligibility": contexto["elegibilidade"],
                    "primaryOutcomes": contexto["desfechos_primarios"],
                },
            })
        niveis = sorted({estudo["level"] for estudo in estudos if estudo["level"] is not None})
        resultados[s] = {
            "queriedAt": dados["consultado_em"],
            "highestLevelInSelection": "humanos" if "humanos" in niveis else None,
            "levelsInSelection": niveis,
            "studies": estudos,
        }
    return resultados


def construir(live, peptideos, catalogo_itens, resultados=None):
    resultados = resultados if resultados is not None else {}
    dados_live = live.get("itens", {})
    peps = {p["nome"]: p for p in peptideos}
    catalogo_itens = list(catalogo_itens)
    nomes_catalogo = {nome for nome, _, _ in catalogo_itens}
    for pep in peptideos:
        if pep.get("_identidadeConfirmada") and pep["nome"] not in nomes_catalogo:
            catalogo_itens.append((pep["nome"], pep["fase"], pep["nome"]))
            nomes_catalogo.add(pep["nome"])
    por_id = {slug(nome): peps.get(nome, {}) for nome, _, _ in catalogo_itens}
    contagem_ids = {}
    for nome, _, _ in catalogo_itens:
        identificador = slug(nome)
        contagem_ids[identificador] = contagem_ids.get(identificador, 0) + 1
    for nome, _, _ in catalogo_itens:
        identificador = slug(nome)
        pep = peps.get(nome, {})
        grupo = pep.get("_identidadeConfirmada")
        if grupo is not None and (
            not isinstance(grupo, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", grupo)
            or grupo not in por_id or por_id[grupo].get("_identidadeConfirmada") != grupo
            or contagem_ids[identificador] != 1 or contagem_ids[grupo] != 1
            or any(pep.get(k) or por_id[grupo].get(k) for k in ("_forma", "_coletaAmbigua", "_desambiguacao", "combo"))
        ):
            raise ValueError(f"{identificador}: identidade confirmada inválida")
    itens = []
    for nome, fase, termo in catalogo_itens:
        pep = peps.get(nome, {})
        item = {} if pep.get("_desambiguacao") or pep.get("_coletaAmbigua") else dados_live.get(slug(nome), {})
        estudos_estruturados = None if pep.get("_desambiguacao") or pep.get("_coletaAmbigua") else resultados.get(slug(nome))
        fda_data = item.get("fdaAprovacao")
        fda_verificado = item.get("fdaVerificadoEm")
        fda_url = "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=BasicSearch.process&searchterm=" + quote(termo)
        ema = item.get("ema")
        ema_verificado = item.get("emaVerificadoEm")
        ema_url = (ema or {}).get("url") or FONTES["ema"]["url"]
        anvisa = item.get("anvisa")
        canada = item.get("canada")
        itens.append({
            "id": slug(nome),
            "name": nome,
            "identityGroup": pep.get("_identidadeConfirmada"),
            "category": pep.get("categoria"),
            "phase": fase,
            "regulatory": {
                "fda": _registro(
                    item, "fda", FONTES["fda"]["nome"], fda_url,
                    "approval_found" if fda_data else "no_approval_match" if fda_verificado else "not_verified",
                    fda_verificado,
                    {"approval": fda_data, "recordsFound": item.get("fdaRegistros"), "label": item.get("bula")},
                ),
                "ema": _registro(
                    item, "ema", FONTES["ema"]["nome"], ema_url,
                    (ema or {}).get("situacao") or ("no_match" if item.get("emaVerificado") else "not_verified"),
                    ema_verificado,
                    ema,
                ),
                "anvisa": _registro(
                    item, "anvisa", FONTES["anvisa"]["nome"], FONTES["anvisa"]["url"],
                    (anvisa or {}).get("situacao") or "not_verified",
                    (anvisa or {}).get("verificadoEm"),
                    anvisa,
                ),
                "healthCanada": _registro(
                    item, "healthCanada", FONTES["healthCanada"]["nome"], FONTES["healthCanada"]["url"],
                    (canada or {}).get("situacao") or "not_verified",
                    (canada or {}).get("verificadoEm"),
                    canada,
                ),
            },
            "research": {
                "clinicalTrials": {
                    "source": FONTES["clinicalTrials"]["nome"],
                    "url": "https://clinicaltrials.gov/search?term=" + quote(termo),
                    "counts": {
                        "studies": item.get("ensaios"),
                        "phase1": item.get("fase1"),
                        "phase2": item.get("fase2"),
                        "phase3": item.get("fase3"),
                        "recruiting": item.get("recrutando"),
                    },
                    "latestRegistryUpdate": item.get("ultimaAtualizacao"),
                    "collection": _consulta(item, "clinicalTrials"),
                    "structuredResults": estudos_estruturados,
                },
                "pubmed": {
                    "source": FONTES["pubmed"]["nome"],
                    "url": "https://pubmed.ncbi.nlm.nih.gov/?term=" + quote(termo),
                    "counts": {
                        "articles": item.get("artigos"),
                        "articlesLast12Months": item.get("artigosAno"),
                        "safetyArticlesLast12Months": item.get("segurancaAno"),
                        "systematicReviewsLast12Months": item.get("revisoesAno"),
                    },
                    "collection": _consulta(item, "pubmed"),
                },
            },
            "limitations": [
                "A ausência de resultados em uma busca não prova ausência de aprovação.",
                "Contagens de estudos e artigos não demonstram eficácia, benefício ou segurança.",
                "O catálogo não é aconselhamento médico, jurídico ou regulatório.",
            ],
        })
    grupos = {}
    for item in itens:
        if item["identityGroup"] is not None:
            grupos.setdefault(item["identityGroup"], []).append(item)
    return {
        "apiVersion": "1.0.0",
        "generatedAt": live.get("geradoEm"),
        "access": "public_free_read_only",
        "lastCollection": {
            k: live.get("execucao", {}).get(k)
            for k in ("iniciadaEm", "concluidaEm", "status", "escopo", "itensProcessados", "itensNoCatalogo", "consultasSemResposta")
        },
        "sources": FONTES,
        "items": sorted(itens, key=lambda x: x["name"].casefold()),
        "identityGroups": [{"id": identificador, "members": sorted(membros, key=lambda x: x["id"])}
                           for identificador, membros in sorted(grupos.items()) if len(membros) > 1],
    }


def gerar():
    if not CACHE.exists():
        raise SystemExit("Catálogo temporário ausente; execute python tools/build.py para gerar a API.")
    if not LIVE.exists():
        raise SystemExit("dados/live-data.json ausente; execute a coleta antes de gerar a API.")
    bruto = json.loads(CACHE.read_text(encoding="utf-8"))
    live = json.loads(LIVE.read_text(encoding="utf-8"))
    peptideos = bruto.get("P", []) if isinstance(bruto, dict) else bruto
    resultado = construir(live, peptideos, catalogo(), carregar_resultados(RESULTADOS))
    ids = [item["id"] for item in resultado["items"]]
    if len(ids) != len(set(ids)) or not {slug(nome) for nome, _, _ in catalogo()}.issubset(ids):
        raise ValueError("A API contém IDs duplicados ou omite registros do catálogo.")
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"API v{resultado['apiVersion']}: {len(ids)} itens em {SAIDA.relative_to(RAIZ)}")
    return resultado


if __name__ == "__main__":
    gerar()
