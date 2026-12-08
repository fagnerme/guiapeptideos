"""Mescla tools/novos/novos_*.py no catalogo (idempotente). Uso: python tools\\mesclar_novos.py"""
import base64, hashlib, json, re, runpy, shutil, stat, subprocess, sys, tempfile, unicodedata, urllib.error, xml.etree.ElementTree as ET, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOVOS = Path(__file__).resolve().parent / "novos"
MARC = NOVOS / "_mesclados.json"
CONFLITOS = NOVOS / "conflitos-identidade.json"
CATS = {"Hormônio", "Metabolismo", "Vitamina", "Suplemento e metabólito", "Longevidade", "Secretagogos de GH",
        "Imunomodulador", "Antimicrobiano", "Neuroproteção", "Gastrointestinal", "Mineral", "Cardiovascular",
        "Mitocondrial", "Nootrópico", "NAD e precursores", "Experimental", "Opioide", "Cosmético", "Antioxidante",
        "Mimético de exercício", "Muscular", "Sexual", "Antitumoral"}
FASES = {"Aprovado", "Fase 1", "Fase 2", "Fase 3", "Em investigação", "Não classificado", "Pré-clínico (animais)", "In vitro", "Descontinuado"}


def slug(n):
    s = unicodedata.normalize("NFD", n)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def js(x):
    return json.dumps(x, ensure_ascii=False)


def _caminho(nome):
    return RAIZ / ("js" if nome == "core.js" else "dados") / nome


def ler(nome):
    return _caminho(nome).read_bytes().decode("utf-8").replace("\r\n", "\n")


def gravar(nome, txt):
    _caminho(nome).write_bytes(txt.encode("utf-8"))


def termos_identidade(item, termo_en=None):
    """Termos de busca são indícios de conflito, não prova de sinonímia."""
    termos = [(item["nome"], "nome")]
    if termo_en:
        termos.append((termo_en, "termo_en"))
    forma = item.get("_forma") or {}
    if forma.get("original"):
        termos.append((forma["original"], "nome_da_forma"))
    for marca in item.get("_marcas") or item.get("marcas") or []:
        termos.append((marca, "marca"))
    for sinonimo in item.get("sinonimos") or []:
        termos.append((sinonimo, "sinonimo_na_fonte"))
    fontes = item.get("fontes") or []
    ids = set(re.findall(r"\bCHEMBL\d+\b", " ".join(fontes), re.I))
    if forma.get("chembl"):
        ids.add(forma["chembl"])
    if len(ids) == 1:
        termos.append((next(iter(ids)), "chembl"))
    return [(valor, origem) for valor, origem in termos if isinstance(valor, str) and slug(valor)]


def indexar_catalogo(peptideos, traducoes):
    indice = {}
    for item in peptideos:
        identificador = slug(item["nome"])
        for termo, origem in termos_identidade(item, traducoes.get(item["nome"])):
            indice.setdefault(slug(termo), {}).setdefault(identificador, {
                "id": identificador, "nome": item["nome"], "termos": []
            })["termos"].append({"termo": termo, "origem": origem})
    return indice


def conflitos_candidato(item, indice):
    conflitos = {}
    termos = termos_identidade(item, item.get("termo_en"))
    for termo, origem in termos:
        for identificador, registro in indice.get(slug(termo), {}).items():
            chave = (identificador, termo, origem)
            conflitos[chave] = {
                "termo_candidato": termo, "origem_candidato": origem,
                "registro": registro,
            }
    return list(conflitos.values())


def incluir_conflitos_lote(itens, limite):
    por_termo, chaves = {}, []
    for posicao, item in enumerate(itens):
        termos = {slug(termo) for termo, _ in termos_identidade(item, item.get("termo_en"))}
        chaves.append(termos)
        for termo in termos:
            por_termo.setdefault(termo, set()).add(posicao)
    selecionados = set(range(min(limite, len(itens))))
    fila = list(selecionados)
    while fila:
        for termo in chaves[fila.pop()]:
            for posicao in por_termo[termo] - selecionados:
                selecionados.add(posicao)
                fila.append(posicao)
    return [item for posicao, item in enumerate(itens) if posicao in selecionados]


def carregar_catalogo_atual():
    import gerar_fichas
    if (RAIZ / "_dump.html").exists():
        raise RuntimeError("Não é seguro gerar o catálogo: _dump.html já existe.")
    dados = gerar_fichas.despejar()
    if not dados or not isinstance(dados.get("P"), list) or not isinstance(dados.get("T"), dict):
        raise RuntimeError("Não foi possível gerar o catálogo atual para validação de identidade.")
    return dados


def auditar_catalogo(dados):
    indice = indexar_catalogo(dados["P"], dados["T"])
    por_endereco = {}
    for item in dados["P"]:
        identificador = slug(item["nome"])
        por_endereco.setdefault(identificador, []).append(item["nome"])
    grupos = [
        {"chave": chave, "registros": list(registros.values())}
        for chave, registros in sorted(indice.items()) if len(registros) > 1
    ]
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "origem": "Catálogo executado em navegador, incluindo medicamentos e formas relacionadas.",
        "registros_analisados": len(dados["P"]),
        "grupos_de_possivel_conflito": grupos,
        "enderecos_duplicados": [
            {"id": identificador, "nomes": nomes}
            for identificador, nomes in sorted(por_endereco.items()) if len(nomes) > 1
        ],
        "limitacao": "Correspondência textual ou de identificador é um indício, não confirma equivalência. "
                     "Marcas podem identificar associações ou produtos diferentes. Não há classificação automática de evidências.",
    }


def revisar_identidade(dados):
    relatorio = auditar_catalogo(dados)
    por_endereco = {}
    for item in dados["P"]:
        por_endereco.setdefault(slug(item["nome"]), []).append(item)
    fontes_por_endereco = {}
    enderecos = {registro["id"] for grupo in relatorio["grupos_de_possivel_conflito"]
                 for registro in grupo["registros"]}
    for identificador in enderecos:
        itens = por_endereco[identificador]
        caminho = RAIZ / "dados" / "bulas" / (identificador + ".json")
        snapshot = None
        if caminho.exists():
            dados_bula = json.loads(caminho.read_text(encoding="utf-8"))
            if not isinstance(dados_bula, dict) or not isinstance(dados_bula.get("bulas"), list):
                raise ValueError(f"Snapshot de bula inválido: {caminho}")
            snapshot = {
                "fonte": dados_bula.get("fonte"),
                "coletadaEm": dados_bula.get("coletadaEm"),
                "bulas": [{"setid": bula.get("setid"), "titulo": bula.get("titulo")}
                          for bula in dados_bula["bulas"]],
            }
        fontes_por_endereco[identificador] = [
            {"nome": item["nome"], "fontes": item.get("fontes") or [],
             "snapshot_bulas": snapshot}
            for item in itens
        ]
    totais = {"identidade_previamente_confirmada": 0, "inconclusivo": 0}
    for grupo in relatorio["grupos_de_possivel_conflito"]:
        identidades = []
        for registro in grupo["registros"]:
            encontrados = por_endereco[registro["id"]]
            registro["fontes_cadastradas"] = fontes_por_endereco[registro["id"]]
            identidades.append(encontrados[0].get("_identidadeConfirmada") if len(encontrados) == 1 else None)
        estado = ("identidade_previamente_confirmada"
                  if identidades and all(identidades) and len(set(identidades)) == 1
                  else "inconclusivo")
        grupo["estado"] = estado
        totais[estado] += 1
    relatorio["resumo_revisao"] = totais
    relatorio["limitacao"] += (
        " As fontes cadastradas e os snapshots de bulas não são consultados ou verificados nesta etapa; "
        "identidades confirmadas são somente as já registradas no catálogo. "
        "Casos inconclusivos permanecem separados. Nenhuma ficha é fundida."
    )
    return relatorio


def gravar_relatorio_identidade(destino, relatorio):
    destino = Path(destino)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent,
                                         delete=False) as arquivo:
            temporario = Path(arquivo.name)
            json.dump(relatorio, arquivo, ensure_ascii=False, indent=2)
            arquivo.write("\n")
        temporario.replace(destino)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


def produtos_dailymed(xml, setid):
    ns = {"h": "urn:hl7-org:v3"}
    documento = ET.fromstring(xml)
    identificador = documento.find("h:setId", ns)
    if identificador is None or (identificador.get("root") or "").lower() != setid.lower():
        raise ValueError("Identificador da bula não corresponde à consulta.")
    produtos = documento.findall(".//h:manufacturedProduct/h:manufacturedProduct", ns)
    if not produtos:
        raise ValueError("Bula sem produtos estruturados.")
    saida = []
    for produto in produtos:
        ativos = []
        for ingrediente in produto.findall("h:ingredient", ns):
            if not (ingrediente.get("classCode") or "").startswith("ACT"):
                continue
            substancia = ingrediente.find("h:ingredientSubstance", ns)
            if substancia is None:
                raise ValueError("Ingrediente ativo sem substância estruturada.")
            nome = substancia.findtext("h:name", default="", namespaces=ns).strip()
            codigo = substancia.find("h:code", ns)
            moiety = substancia.find("h:activeMoiety/h:activeMoiety", ns)
            nome_base = moiety.findtext("h:name", default="", namespaces=ns).strip() if moiety is not None else ""
            if not nome or codigo is None or not codigo.get("code"):
                raise ValueError("Ingrediente ativo sem nome ou código.")
            ativos.append({"nome": nome, "codigo": codigo.get("code"), "nome_base": nome_base})
        if not ativos:
            raise ValueError("Produto sem ingrediente ativo estruturado.")
        saida.append(ativos)
    return saida


def validar_fontes_dailymed(relatorio, dados, anterior, baixar, limite=40):
    if __package__:
        from . import atualizar
    else:
        import atualizar
    agora = datetime.now(timezone.utc)
    antigas = anterior.get("fontes_dailymed", {}) if isinstance(anterior, dict) else {}
    if not isinstance(antigas, dict):
        raise ValueError("Registro anterior de fontes DailyMed inválido.")
    documentos = {}
    for grupo in relatorio["grupos_de_possivel_conflito"]:
        for registro in grupo["registros"]:
            for fonte in registro["fontes_cadastradas"]:
                snapshot = fonte["snapshot_bulas"]
                if snapshot:
                    for bula in snapshot["bulas"]:
                        setid = bula.get("setid")
                        if not isinstance(setid, str) or not re.fullmatch(
                                r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", setid):
                            raise ValueError(f"Identificador DailyMed inválido: {setid!r}")
                        documentos[setid.lower()] = None
    for setid in documentos:
        antigo = antigas.get(setid)
        if antigo is not None:
            if not isinstance(antigo, dict) or not isinstance(antigo.get("consultado_em"), str):
                raise ValueError(f"Consulta DailyMed anterior inválida: {setid}")
            try:
                consultado = datetime.fromisoformat(antigo["consultado_em"])
            except ValueError as erro:
                raise ValueError(f"Data de consulta DailyMed inválida: {setid}") from erro
            if consultado.tzinfo is None or consultado > agora or antigo.get("estado") not in ("falha", "consultada"):
                raise ValueError(f"Consulta DailyMed anterior inválida: {setid}")
            documentos[setid] = antigo
    pendentes = sorted(
        (setid for setid, resultado in documentos.items()
         if resultado is None or datetime.fromisoformat(resultado["consultado_em"]) < agora - timedelta(days=7)),
        key=lambda setid: (documentos[setid]["consultado_em"] if documentos[setid] else "", setid),
    )
    for setid in pendentes[:limite]:
        url = f"https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{setid}.xml"
        try:
            xml = baixar(url)
            produtos = produtos_dailymed(xml, setid)
            resultado = {"estado": "consultada", "produtos": produtos,
                         "sha256_xml": hashlib.sha256(xml).hexdigest()}
        except (urllib.error.URLError, OSError, ET.ParseError, ValueError) as erro:
            resultado = {"estado": "falha", "erro": str(erro)}
            print(f"DailyMed {setid}: falha na consulta ou validação: {erro}", flush=True)
        documentos[setid] = {"url": url, "consultado_em": agora.isoformat(), **resultado}
    for grupo in relatorio["grupos_de_possivel_conflito"]:
        for registro in grupo["registros"]:
            for fonte in registro["fontes_cadastradas"]:
                termo = dados["T"].get(fonte["nome"]) or fonte["nome"]
                alvo = atualizar.normalizar_ingrediente(termo)
                snapshot = fonte["snapshot_bulas"]
                if not snapshot:
                    continue
                for bula in snapshot["bulas"]:
                    resultado = documentos[bula["setid"].lower()]
                    estado = "nao_consultada"
                    if resultado and resultado["estado"] == "falha":
                        estado = "falha"
                    elif resultado and resultado["estado"] == "consultada":
                        if datetime.fromisoformat(resultado["consultado_em"]) < agora - timedelta(days=7):
                            estado = "consulta_desatualizada"
                        else:
                            corresponde = bool(alvo) and all(
                                len(produto) == 1 and alvo in {
                                    atualizar.normalizar_ingrediente(produto[0]["nome"]),
                                    atualizar.normalizar_ingrediente(produto[0]["nome_base"]),
                                } for produto in resultado["produtos"]
                            )
                            estado = "nome_compativel" if corresponde else "nao_confirmada"
                    bula["validacao"] = {"estado": estado, "termo_referencia": termo}
    relatorio["fontes_dailymed"] = documentos
    relatorio["limitacao"] += (
        " A conferência DailyMed compara o nome de referência ao ingrediente ou fração ativa "
        "estruturada, não comprova a identidade da ficha, equivalência entre formas ou aprovação."
    )
    return relatorio


def planejar_consolidacao(dados, principal, outro, raiz):
    if not all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s) for s in (principal, outro)) or principal == outro:
        raise ValueError("Informe dois identificadores distintos e válidos.")
    registros = {}
    for identificador in (principal, outro):
        encontrados = [p for p in dados["P"] if slug(p["nome"]) == identificador]
        if len(encontrados) != 1:
            raise ValueError(f"Identificador {identificador!r} não corresponde a exatamente uma ficha.")
        registros[identificador] = encontrados[0]
    termos = {principal, outro, *(p["nome"].casefold() for p in registros.values())}
    referencias = []
    extensoes_texto = {".js", ".json", ".html", ".py", ".md", ".xml", ".yml", ".yaml", ".svg"}
    extensoes_binarias = {".png", ".jpg", ".jpeg", ".webp"}
    caminhos = [p for p in raiz.iterdir() if p.is_file()]
    for pasta in ("dados", "js", "tools", "fichas", "comparar", "api", "cards", ".github"):
        diretorio = raiz / pasta
        if diretorio.is_dir():
            caminhos.extend(p for p in diretorio.rglob("*") if p.is_file())
    for caminho in sorted(caminhos):
        if caminho.is_symlink() or "__pycache__" in caminho.parts or caminho.suffix.lower() not in extensoes_texto | extensoes_binarias:
            continue
        relativo = caminho.relative_to(raiz).as_posix()
        nome_corresponde = any(t in relativo.casefold() for t in (principal, outro))
        if caminho.suffix.lower() in extensoes_binarias and not nome_corresponde:
            continue
        conteudo = caminho.read_bytes()
        termos_encontrados = []
        if caminho.suffix.lower() in extensoes_texto:
            texto = conteudo.decode("utf-8").casefold()
            termos_encontrados = sorted(t for t in termos if t in texto)
        if nome_corresponde or termos_encontrados:
            referencias.append({"arquivo": relativo, "sha256": hashlib.sha256(conteudo).hexdigest(),
                                "nome_corresponde": nome_corresponde, "termos": termos_encontrados})
    a, b = registros[principal], registros[outro]
    diferencas = [k for k in sorted(a.keys() | b.keys()) if k not in a or k not in b or a[k] != b[k]]
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "principal_proposto": principal, "outro": outro,
        "registros": registros, "campos_diferentes": diferencas,
        "arquivos_com_indicios": referencias,
        "limitacoes": [
            "Somente diagnóstico: nenhuma equivalência foi confirmada e nenhuma ficha foi alterada.",
            "A busca textual e por nome de arquivo pode omitir referências indiretas, sinônimos, arquivos binários e dados externos.",
            "Os hashes não são cópias de segurança; dados locais dos usuários e versões anteriores não foram capturados.",
            "A consolidação e a reversão ainda exigem planejamento e validação humana.",
        ],
    }


def caminho_backup(raiz, nome):
    if (not isinstance(nome, str) or "\\" in nome
            or any(p in ("", ".", "..") for p in nome.split("/"))):
        raise ValueError(f"Caminho inválido no backup: {nome!r}")
    relativo = Path(nome)
    if (relativo.is_absolute() or relativo.drive or not relativo.parts
            or any(p in (".", "..") or ":" in p for p in relativo.parts)
            or any(p.casefold() in (".git", ".copilot") for p in relativo.parts)):
        raise ValueError(f"Caminho inválido no backup: {nome!r}")
    if any((raiz.joinpath(*relativo.parts[:i])).is_symlink() for i in range(1, len(relativo.parts) + 1)):
        raise ValueError(f"Link simbólico não permitido no backup: {nome}")
    caminho = raiz / relativo
    if not caminho.resolve().is_relative_to(raiz):
        raise ValueError(f"Caminho fora do projeto: {nome}")
    return caminho


def backup_consolidacao(plano, raiz, destino):
    referencias = plano.get("arquivos_com_indicios")
    if not isinstance(referencias, list) or not referencias:
        raise ValueError("O diagnóstico não contém arquivos para backup.")
    raiz = raiz.resolve()
    arquivos, vistos = [], set()
    for ref in referencias:
        if not isinstance(ref, dict) or not isinstance(ref.get("arquivo"), str):
            raise ValueError("Referência inválida no diagnóstico.")
        nome = ref["arquivo"]
        caminho = caminho_backup(raiz, nome)
        chave = Path(nome).as_posix().casefold()
        if chave in vistos:
            raise ValueError(f"Arquivo duplicado no diagnóstico: {nome}")
        vistos.add(chave)
        if not caminho.is_file():
            raise ValueError(f"Arquivo não encontrado: {nome}")
        conteudo = caminho.read_bytes()
        if hashlib.sha256(conteudo).hexdigest() != ref.get("sha256"):
            raise ValueError(f"Arquivo alterado após o diagnóstico: {nome}")
        arquivos.append((Path(nome).as_posix(), conteudo))
    for nome, conteudo in arquivos:
        if (raiz / Path(nome)).read_bytes() != conteudo:
            raise ValueError(f"Arquivo alterado durante o backup: {nome}")
    criado = False
    completo = False
    try:
        with Path(destino).open("xb") as saida:
            criado = True
            with zipfile.ZipFile(saida, "w", compression=zipfile.ZIP_DEFLATED) as copia:
                copia.writestr("diagnostico.json", json.dumps(plano, ensure_ascii=False, indent=2) + "\n")
                for nome, conteudo in arquivos:
                    copia.writestr("arquivos/" + nome, conteudo)
        with zipfile.ZipFile(destino, "r") as copia:
            if copia.testzip() is not None:
                raise ValueError("O backup não passou na verificação de integridade.")
            for nome, conteudo in arquivos:
                if copia.read("arquivos/" + nome) != conteudo:
                    raise ValueError(f"Conteúdo inválido no backup: {nome}")
        completo = True
    finally:
        if criado and not completo:
            Path(destino).unlink()
    return len(arquivos)


def ler_backup_consolidacao(backup, raiz):
    with zipfile.ZipFile(backup) as copia:
        nomes = copia.namelist()
        if len(nomes) != len(set(nomes)) or "diagnostico.json" not in nomes:
            raise ValueError("Backup inválido: arquivos duplicados ou diagnóstico ausente.")
        plano = json.loads(copia.read("diagnostico.json"))
        referencias = plano.get("arquivos_com_indicios")
        if not isinstance(referencias, list) or not referencias:
            raise ValueError("Backup inválido: diagnóstico sem arquivos.")
        arquivos = {}
        vistos = set()
        for ref in referencias:
            if not isinstance(ref, dict):
                raise ValueError("Backup inválido: referência inválida.")
            nome = ref.get("arquivo")
            caminho_backup(raiz, nome)
            chave = nome.casefold()
            if chave in vistos or "arquivos/" + nome not in nomes:
                raise ValueError(f"Backup inválido: arquivo duplicado ou ausente: {nome}")
            vistos.add(chave)
            conteudo = copia.read("arquivos/" + nome)
            if hashlib.sha256(conteudo).hexdigest() != ref.get("sha256"):
                raise ValueError(f"Backup inválido: conteúdo alterado: {nome}")
            arquivos[nome] = conteudo
        if set(nomes) != {"diagnostico.json", *("arquivos/" + nome for nome in arquivos)}:
            raise ValueError("Backup inválido: contém arquivos não previstos no diagnóstico.")
    return plano, arquivos


def recuperar_backup_em_pasta(backup, raiz, destino):
    plano, arquivos = ler_backup_consolidacao(backup, raiz.resolve())
    destino = Path(destino)
    destino.mkdir()
    try:
        with (destino / "diagnostico.json").open("x", encoding="utf-8") as saida:
            json.dump(plano, saida, ensure_ascii=False, indent=2)
            saida.write("\n")
        for nome, conteudo in arquivos.items():
            caminho = destino / "arquivos" / Path(nome)
            caminho.parent.mkdir(parents=True, exist_ok=True)
            with caminho.open("xb") as saida:
                saida.write(conteudo)
    except OSError as erro:
        raise OSError(f"Recuperação incompleta em {destino}; nenhum arquivo existente foi substituído.") from erro
    return len(arquivos)


def comparar_backup(backup, raiz):
    raiz = raiz.resolve()
    _, arquivos = ler_backup_consolidacao(backup, raiz)
    comparacao = []
    for nome, original in arquivos.items():
        caminho = caminho_backup(raiz, nome)
        if caminho.exists() and not caminho.is_file():
            raise ValueError(f"O caminho atual não é um arquivo: {nome}")
        atual = caminho.read_bytes() if caminho.exists() else None
        comparacao.append({
            "arquivo": nome,
            "estado": "ausente" if atual is None else "inalterado" if atual == original else "alterado",
            "sha256_backup": hashlib.sha256(original).hexdigest(),
            "sha256_atual": hashlib.sha256(atual).hexdigest() if atual is not None else None,
        })
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "arquivos": comparacao,
        "limitacao": "A comparação não identifica a origem das alterações, não altera arquivos e só cobre o backup parcial.",
    }


def executar_patch(raiz, patch, *opcoes):
    resultado = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-C", str(raiz), "apply", *opcoes, "-"],
        input=patch, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if resultado.returncode:
        erro = resultado.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"Git recusou a alteração: {erro}")
    return resultado.stdout


def validar_patch_consolidacao(raiz, patch):
    if re.search(rb"^(?:new file mode|new mode|old mode|deleted file mode) 120000\r?$", patch, re.M):
        raise ValueError("Alterações de links simbólicos não são permitidas.")
    estatisticas = executar_patch(raiz, patch, "--numstat", "-z")
    registros = estatisticas.split(b"\0")
    if not estatisticas or registros[-1] != b"":
        raise ValueError("Patch sem arquivos ou com estatísticas inválidas.")
    vistos, nomes = set(), []
    for registro in registros[:-1]:
        partes = registro.split(b"\t", 2)
        if len(partes) != 3 or not partes[2]:
            raise ValueError("Renomeações ou caminhos inválidos não são permitidos no patch.")
        nome = partes[2].decode("utf-8")
        caminho_backup(raiz, nome)
        if nome.casefold() in vistos:
            raise ValueError(f"Arquivo repetido no patch: {nome}")
        vistos.add(nome.casefold())
        nomes.append(nome)
    return nomes


def estado_arquivo(raiz, nome):
    caminho = caminho_backup(raiz, nome)
    if not caminho.exists():
        return None
    if not caminho.is_file():
        raise ValueError(f"O caminho não é um arquivo: {nome}")
    return {
        "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest(),
        "modo": stat.S_IMODE(caminho.stat().st_mode),
    }


def aplicar_patch_consolidacao(raiz, patch, registro):
    raiz = raiz.resolve()
    conteudo = Path(patch).read_bytes()
    nomes = validar_patch_consolidacao(raiz, conteudo)
    if Path(registro).resolve() in {caminho_backup(raiz, nome).resolve() for nome in nomes}:
        raise ValueError("O registro não pode ser um dos arquivos alterados.")
    executar_patch(raiz, conteudo, "--check")
    antes = {nome: estado_arquivo(raiz, nome) for nome in nomes}
    with tempfile.TemporaryDirectory() as pasta:
        copia = Path(pasta).resolve()
        for nome in nomes:
            origem = caminho_backup(raiz, nome)
            if antes[nome] is not None:
                destino = caminho_backup(copia, nome)
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origem, destino)
        if {nome: estado_arquivo(copia, nome) for nome in nomes} != antes:
            raise ValueError("Arquivo alterado durante a preparação da consolidação.")
        executar_patch(copia, conteudo)
        depois = {nome: estado_arquivo(copia, nome) for nome in nomes}
        executar_patch(copia, conteudo, "--reverse")
        if {nome: estado_arquivo(copia, nome) for nome in nomes} != antes:
            raise ValueError("O patch não recupera exatamente os arquivos originais.")
    if {nome: estado_arquivo(raiz, nome) for nome in nomes} != antes:
        raise ValueError("Arquivo alterado durante a preparação da consolidação.")
    registro_dados = {
        "formato": "consolidacao-patch-v1",
        "patch_base64": base64.b64encode(conteudo).decode("ascii"),
        "antes": antes, "depois": depois,
    }
    with Path(registro).open("x", encoding="utf-8") as saida:
        json.dump(registro_dados, saida, ensure_ascii=False, indent=2)
        saida.write("\n")
    executar_patch(raiz, conteudo)
    if {nome: estado_arquivo(raiz, nome) for nome in nomes} != depois:
        raise RuntimeError("Os arquivos após a aplicação diferem do estado previsto; confira o registro.")


def reverter_patch_consolidacao(raiz, registro):
    raiz = raiz.resolve()
    dados = json.loads(Path(registro).read_text(encoding="utf-8"))
    if (not isinstance(dados, dict) or dados.get("formato") != "consolidacao-patch-v1"
            or not isinstance(dados.get("patch_base64"), str)
            or not isinstance(dados.get("antes"), dict) or not isinstance(dados.get("depois"), dict)):
        raise ValueError("Registro de consolidação inválido.")
    conteudo = base64.b64decode(dados["patch_base64"], validate=True)
    nomes = validar_patch_consolidacao(raiz, conteudo)
    if Path(registro).resolve() in {caminho_backup(raiz, nome).resolve() for nome in nomes}:
        raise ValueError("O registro não pode ser um dos arquivos alterados.")
    if set(nomes) != set(dados["antes"]) or set(nomes) != set(dados["depois"]):
        raise ValueError("Registro incompatível com os arquivos do patch.")
    if {nome: estado_arquivo(raiz, nome) for nome in nomes} != dados["depois"]:
        raise ValueError("Arquivos alterados após a consolidação; reversão recusada.")
    executar_patch(raiz, conteudo, "--reverse", "--check")
    executar_patch(raiz, conteudo, "--reverse")
    if {nome: estado_arquivo(raiz, nome) for nome in nomes} != dados["antes"]:
        raise RuntimeError("Os arquivos revertidos diferem do estado original; confira o registro.")


def registrar_conflitos(conflitos):
    CONFLITOS.write_text(json.dumps({
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "aviso": "Candidatos preservados; correspondências não confirmam equivalência.",
        "candidatos": conflitos,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    if "--revisar-identidade" in sys.argv:
        if len(sys.argv) not in (3, 4) or sys.argv[1] != "--revisar-identidade" or (len(sys.argv) == 4 and sys.argv[3] != "--validar-fontes"):
            raise SystemExit("Uso: --revisar-identidade RELATORIO.json [--validar-fontes]")
        dados = carregar_catalogo_atual()
        resultado = revisar_identidade(dados)
        if len(sys.argv) == 4:
            import coletar_bulas
            caminho = Path(sys.argv[2])
            anterior = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
            resultado = validar_fontes_dailymed(resultado, dados, anterior, coletar_bulas.baixar)
        gravar_relatorio_identidade(sys.argv[2], resultado)
        print("Revisão conservadora:", resultado["resumo_revisao"],
              "| nenhuma ficha foi fundida.")
        return
    if "--aplicar-consolidacao" in sys.argv:
        if len(sys.argv) != 4 or sys.argv[1] != "--aplicar-consolidacao":
            raise SystemExit("Uso: --aplicar-consolidacao ALTERACAO.patch REGISTRO.json")
        aplicar_patch_consolidacao(RAIZ, sys.argv[2], sys.argv[3])
        print("Alteração aplicada; o patch registrado permite tentar a reversão.")
        return
    if "--reverter-consolidacao" in sys.argv:
        if len(sys.argv) != 3 or sys.argv[1] != "--reverter-consolidacao":
            raise SystemExit("Uso: --reverter-consolidacao REGISTRO.json")
        reverter_patch_consolidacao(RAIZ, sys.argv[2])
        print("Alteração revertida.")
        return
    if "--comparar-backup" in sys.argv:
        if len(sys.argv) != 4 or sys.argv[1] != "--comparar-backup":
            raise SystemExit("Uso: --comparar-backup BACKUP.zip RELATORIO.json")
        resultado = comparar_backup(Path(sys.argv[2]), RAIZ)
        with Path(sys.argv[3]).open("x", encoding="utf-8") as saida:
            json.dump(resultado, saida, ensure_ascii=False, indent=2)
            saida.write("\n")
        print(f"Comparados {len(resultado['arquivos'])} arquivos. Nenhuma ficha foi alterada.")
        return
    if "--recuperar-backup" in sys.argv:
        if len(sys.argv) != 4 or sys.argv[1] != "--recuperar-backup":
            raise SystemExit("Uso: --recuperar-backup BACKUP.zip PASTA_NOVA")
        total = recuperar_backup_em_pasta(Path(sys.argv[2]), RAIZ, Path(sys.argv[3]))
        print(f"Recuperados {total} arquivos em pasta nova. Nenhuma ficha foi alterada.")
        return
    if "--backup-consolidacao" in sys.argv:
        if len(sys.argv) != 4 or sys.argv[1] != "--backup-consolidacao":
            raise SystemExit("Uso: --backup-consolidacao RELATORIO.json BACKUP.zip")
        plano = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        total = backup_consolidacao(plano, RAIZ, Path(sys.argv[3]))
        print(f"Backup verificado: {total} arquivos. Nenhuma ficha foi alterada.")
        return
    if "--planejar-consolidacao" in sys.argv:
        if len(sys.argv) != 5 or sys.argv[1] != "--planejar-consolidacao":
            raise SystemExit("Uso: --planejar-consolidacao SLUG_PRINCIPAL SLUG_OUTRO RELATORIO.json")
        principal, outro, destino = sys.argv[2:]
        resultado = planejar_consolidacao(carregar_catalogo_atual(), principal, outro, RAIZ)
        with Path(destino).open("x", encoding="utf-8") as arquivo:
            json.dump(resultado, arquivo, ensure_ascii=False, indent=2)
            arquivo.write("\n")
        print("Diagnóstico criado; nenhuma ficha foi alterada. Arquivos com indícios:", len(resultado["arquivos_com_indicios"]))
        return
    if "--auditar" in sys.argv:
        pos = sys.argv.index("--auditar")
        if len(sys.argv) <= pos + 1:
            raise SystemExit("Informe o caminho do relatório após --auditar.")
        resultado = auditar_catalogo(carregar_catalogo_atual())
        Path(sys.argv[pos + 1]).write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("registros analisados:", resultado["registros_analisados"],
              "| grupos de possíveis conflitos:", len(resultado["grupos_de_possivel_conflito"]))
        return
    feitos = set(json.loads(MARC.read_text("utf-8"))) if MARC.exists() else set()
    itens, por_slug = [], {}
    for f in sorted(NOVOS.glob("novos_*.py")):
        lista = runpy.run_path(str(f))["NOVOS"]
        for it in lista:
            s = slug(it["nome"])
            if s in feitos:
                continue
            itens.append((s, it))
            por_slug.setdefault(s, []).append((f.name, it))
    data = ler("data.js")
    existentes = {slug(m) for m in re.findall(r'P\("([^"]+)"', data)}
    existentes |= {slug(m) for m in re.findall(r'nome:\s*"([^"]+)"', data)}
    if not itens:
        if CONFLITOS.exists():
            registrar_conflitos([])
        print("nada a mesclar"); return
    dados_atuais = carregar_catalogo_atual()
    indice = indexar_catalogo(dados_atuais["P"], dados_atuais["T"])
    indice_lote = {}
    for _, it in itens:
        for chave, registros in indexar_catalogo([it], {it["nome"]: it.get("termo_en")}).items():
            indice_lote.setdefault(chave, {}).update(registros)
    mecs = ler("data-mecanismos.js")
    alvos = ler("data-alvos.js")
    ids_fam = set(re.findall(r'id:\s*"([^"]+)"', mecs))
    chaves_alvo = set(re.findall(r'^\s*([a-z0-9_]+):\s*\{\s*nome', alvos, re.M))
    novos, conflitos = [], []
    for s, it in itens:
        if len(por_slug[s]) > 1:
            conflitos.append({
                "nome": it["nome"],
                "conflitos": [
                    {"termo_candidato": it["nome"], "origem_candidato": "nome",
                     "registro": {"id": s, "nome": outro["nome"], "arquivo": arquivo}}
                    for arquivo, outro in por_slug[s]
                ],
            })
            continue
        achados_lote = [
            c for c in conflitos_candidato(it, indice_lote)
            if c["registro"]["id"] != s
        ]
        if achados_lote:
            conflitos.append({"nome": it["nome"], "conflitos": achados_lote})
            continue
        if s in existentes:
            conflitos.append({"nome": it["nome"], "conflitos": conflitos_candidato(it, indice)})
            continue
        if it.get("categoria") not in CATS:
            print("categoria invalida", it["nome"], it.get("categoria")); continue
        if it.get("fase") not in FASES:
            print("fase invalida", it["nome"], it.get("fase")); continue
        if it.get("familia") not in ids_fam:
            print("familia invalida", it["nome"], it.get("familia")); continue
        achados = conflitos_candidato(it, indice)
        if achados:
            conflitos.append({"nome": it["nome"], "conflitos": achados})
            continue
        novos.append((s, it))
        indice_novo = indexar_catalogo([it], {it["nome"]: it.get("termo_en")})
        for chave, registros in indice_novo.items():
            indice.setdefault(chave, {}).update(registros)
    registrar_conflitos(conflitos)
    if conflitos:
        print("PENDENTES: possíveis conflitos de identidade; candidatos preservados para validação:")
        for conflito in conflitos:
            print("  %s: %s" % (conflito["nome"], ", ".join(sorted({
                c["registro"]["nome"] for c in conflito["conflitos"]
            }))))
    if not novos:
        print("nada a mesclar"); return
    ps, extra, det, vias, farm, tl, ten, alv = [], [], [], [], [], [], [], []
    for s, it in novos:
        ps.append("P(%s, %s, %s, %s, %s, %s, %s, %s);" % tuple(js(it[k]) for k in (
            "nome", "categoria", "fase", "status", "mecanismo", "evidencia", "riscos", "fontes")))
        extra.append("  %s: [%s, %s]," % (js(it["nome"]), js(it["oque"]), js(it["beneficios"])))
        d = it["det"]
        det.append("  %s: %s," % (js(s), js({k: d[k] for k in ("oque", "age", "hist", "estudos", "evitar")})))
        if it.get("vias"):
            vias.append("  %s: %s," % (js(s), js(it["vias"])))
        f = it.get("farmaco")
        if f:
            farm.append("  %s: %s," % (js(s), js({"h": f.get("h"), "txt": f.get("txt", ""), "arm": f.get("arm", "")})))
        if it.get("timeline"):
            tl.append("  %s: %s," % (js(it["nome"]), js(it["timeline"])))
        if it.get("termo_en"):
            ten.append("%s: %s" % (js(it["nome"]), js(it["termo_en"])))
        for a in it.get("alvos", []):
            if a in chaves_alvo:
                alv.append('if (ALVOS[%s]) ALVOS[%s].peps.push(%s);' % (js(a), js(a), js(s)))
        # familia
        m = re.search(r'id:\s*"%s".*?peptideos:\s*\[' % re.escape(it["familia"]), mecs, re.S)
        if m:
            i, instr = m.end(), False
            while True:
                c = mecs[i]
                if instr:
                    if c == "\\":
                        i += 1
                    elif c == '"':
                        instr = False
                elif c == '"':
                    instr = True
                elif c == "]":
                    break
                i += 1
            vazio = mecs[m.end():i].strip() == ""
            mecs = mecs[:i] + ("" if vazio else ", ") + js(it["nome"]) + mecs[i:]
    marc = "\nP_NOVOS_ANCORA"
    # data.js: apos a ultima chamada P(
    ult = [m for m in re.finditer(r'^P\(.*$', data, re.M)][-1]
    data = data[:ult.end()] + "\n" + "\n".join(ps) + data[ult.end():]
    gravar("data.js", data)
    gravar("data-mecanismos.js", mecs)
    ant = "\nPEPTIDES.forEach(p => {\n  const e = EXTRA[p.nome];"
    xt = ler("data-extra.js")
    bloco_extra = "\nObject.assign(EXTRA, {\n" + "\n".join(extra) + "\n});\n"
    # o laço que aplica EXTRA às fichas deve rodar depois de todos os blocos
    gravar("data-extra.js", xt.replace(ant, bloco_extra + ant, 1) if ant in xt else xt + bloco_extra)
    gravar("data-detalhes.js", ler("data-detalhes.js") + "\nObject.assign(DETALHES, {\n" + "\n".join(det) + "\n});\n")
    gravar("data-vias.js", ler("data-vias.js") + "\nObject.assign(VIAS, {\n" + "\n".join(vias) + "\n});\n")
    gravar("data-farmaco.js", ler("data-farmaco.js") + "\nObject.assign(FARMACO, {\n" + "\n".join(farm) + "\n});\n")
    gravar("data-timeline.js", ler("data-timeline.js") + "\nObject.assign(TIMELINE, {\n" + "\n".join(tl) + "\n});\n")
    gravar("data-alvos.js", alvos + "\n" + "\n".join(alv) + "\n")
    gravar("core.js", ler("core.js") + "\nObject.assign(TERMO_EN, {" + ", ".join(ten) + "});\n")
    feitos |= {s for s, _ in novos}
    for var, ok in (("AUTO_DADOS", lambda a: a is True), ("DSLD_DADOS", lambda a: a == "dsld")):
        autos = [s for s, it in novos if ok(it.get("auto"))]
        if autos:
            gravar("data-extra.js", ler("data-extra.js") + "\nvar %s = (typeof %s !== \"undefined\" ? %s : []).concat(" % (var, var, var) + js(autos) + ");\n")
    MARC.write_text(json.dumps(sorted(feitos)), "utf-8")
    print("mesclados:", len(novos))
    print("slugs:", " ".join(s for s, _ in novos))


if __name__ == "__main__":
    main()
