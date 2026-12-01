montarLayout();
const total = PEPTIDES.length;
const revisados = Object.keys(REVISOES).length;
const pend = Object.entries(REVISAO_PENDENTE).filter(([s]) => porSlug(s));
const TIPOS_REVISAO = { aprovacao: "✅ Aprovação", seguranca: "⚠️ Segurança", estudos: "🧪 Estudos", conteudo: "📚 Pesquisa", fase: "🔬 Fase" };
document.getElementById("resumo-revisao").innerHTML =
  `<b>${revisados}</b> ${tr("de")} <b>${total}</b> ${tr("fichas têm revisão por profissional de saúde registrada.")} <b>${pend.length}</b> ${tr("fichas têm sinais automáticos pendentes de revisão.")}`;
/* Por ficha: do mais novo ao mais antigo, só o aviso mais recente do ClinicalTrials (os antigos repetem os mesmos números) */
const itensRevisao = l => {
  let viu = false;
  return l.slice().sort((a, b) => b.data.localeCompare(a.data)).filter(x => {
    if (!/ClinicalTrials/.test(x.texto)) return true;
    if (viu) return false;
    return (viu = true);
  });
};
const buscaRevisao = document.getElementById("busca-revisao");
const tipoRevisao = document.getElementById("tipo-revisao");
function filtrarRevisao() {
  const busca = semAcento(buscaRevisao.value.trim().toLowerCase()), tipo = tipoRevisao.value;
  const filtrados = pend.filter(([s, sinais]) =>
    semAcento(porSlug(s).nome.toLowerCase()).includes(busca) && (!tipo || sinais.some(x => x.tipo === tipo))
  );
  document.getElementById("contagem-revisao").textContent = `${filtrados.length} de ${pend.length} fichas com sinais pendentes.`;
  document.getElementById("lista-revisao").innerHTML = filtrados.length
    ? filtrados.map(([s, l]) => `<section class="boas"><h3><a href="${urlPeptideo(porSlug(s).nome)}">${esc(porSlug(s).nome)}</a></h3><ul class="sinais-lista">${itensRevisao(tipo ? l.filter(x => x.tipo === tipo) : l).map(x => `<li class="sinal"><span class="sinal-data">${esc(dataMarco(x.data))}</span><span class="sinal-corpo"><b>${esc(TIPOS_REVISAO[x.tipo] || x.tipo)}</b><span>${esc(notaAuto(x.texto))}</span>${x.fato ? `<small>${tr("data do fato")}: ${esc(dataMarco(x.fato))}</small>` : ""}</span></li>`).join("")}</ul></section>`).join("")
    : `<p>${pend.length ? "Nenhuma ficha encontrada para estes filtros." : "Nenhum sinal pendente no momento."}</p>`;
}
buscaRevisao.addEventListener("input", filtrarRevisao);
tipoRevisao.addEventListener("change", filtrarRevisao);
filtrarRevisao();

const fontesQualidade = { clinicalTrials: "ClinicalTrials.gov", pubmed: "PubMed", fda: "FDA", ema: "EMA", anvisa: "Anvisa", healthCanada: "Health Canada" };
const rotulosQualidade = { ok: "Consulta concluída", parcial: "Consulta parcial", falha: "Consulta falhou", desconhecido: "Estado não registrado" };
const qualidadeBusca = document.getElementById("qualidade-busca"), qualidadeFonte = document.getElementById("qualidade-fonte");
const qualidadeSituacao = document.getElementById("qualidade-situacao"), qualidadeLista = document.getElementById("qualidade-lista");
const qualidadeMais = document.getElementById("qualidade-mais"), qualidadeContagem = document.getElementById("qualidade-contagem");
let consultasQualidade = [], limiteQualidade = 30;
function prepararQualidade(itens) {
  if (!itens || typeof itens !== "object" || Array.isArray(itens)) throw new Error("Dados por ficha indisponíveis");
  const agora = Date.now(), limite = 8 * 24 * 60 * 60 * 1000;
  consultasQualidade = Object.entries(itens).flatMap(([s, dados]) => {
    const nome = porSlug(s)?.nome || s;
    return Object.entries(fontesQualidade).map(([fonte, nomeFonte]) => {
      const estado = dados?.fontesStatus?.[fonte];
      const status = ["ok", "parcial", "falha"].includes(estado?.status) ? estado.status : "desconhecido";
      const tempo = Date.parse(estado?.ultimaConsultaCompletaEm || "");
      const dataValida = Number.isFinite(tempo) && tempo <= agora;
      return { slug: s, nome, fonte, nomeFonte, status, tempo: dataValida ? tempo : null,
        desatualizada: dataValida && agora - tempo > limite, semData: !dataValida };
    });
  });
  [qualidadeBusca, qualidadeFonte, qualidadeSituacao].forEach(el => { el.disabled = false; });
  renderQualidade();
}
function renderQualidade() {
  const busca = semAcento(qualidadeBusca.value.trim().toLowerCase()), fonte = qualidadeFonte.value, situacao = qualidadeSituacao.value;
  const filtradas = consultasQualidade.filter(x => {
    const incompleta = x.status === "parcial" || x.status === "falha";
    const desconhecida = x.status === "desconhecido" || x.semData;
    return (!busca || semAcento(x.nome.toLowerCase()).includes(busca) || x.slug.includes(busca))
      && (!fonte || x.fonte === fonte)
      && (situacao === "todas" || situacao === "pendentes" && (incompleta || x.desatualizada || desconhecida)
        || situacao === "incompleta" && incompleta || situacao === "desatualizada" && x.desatualizada
        || situacao === "desconhecida" && desconhecida);
  });
  const exibidas = filtradas.slice(0, limiteQualidade);
  qualidadeContagem.textContent = `${exibidas.length} de ${filtradas.length} consultas exibidas · ${consultasQualidade.length} no snapshot publicado.`;
  qualidadeLista.innerHTML = exibidas.length ? exibidas.map(x => {
    const nome = porSlug(x.slug) ? `<a href="${urlPeptideo(x.nome)}">${esc(x.nome)}</a>` : esc(x.nome);
    const completa = x.semData ? tr("data da última consulta completa ausente ou inválida") : `${tr("última consulta completa")}: ${esc(new Date(x.tempo).toLocaleString(LOCALE))}`;
    return `<li>${nome} · ${esc(x.nomeFonte)} · ${esc(rotulosQualidade[x.status])} · ${completa}${x.desatualizada ? ` · <b>${tr("desatualizada")}</b>` : ""}</li>`;
  }).join("") : `<li>${tr("Nenhuma consulta encontrada para estes filtros.")}</li>`;
  qualidadeMais.hidden = exibidas.length >= filtradas.length;
}
[qualidadeBusca, qualidadeFonte, qualidadeSituacao].forEach(el => el.addEventListener(el === qualidadeBusca ? "input" : "change", () => {
  limiteQualidade = 30;
  renderQualidade();
}));
qualidadeMais.addEventListener("click", () => { limiteQualidade += 30; renderQualidade(); });

getJson("dados/live-data.json").then(snap => {
  const status = document.getElementById("status-coleta");
  const log = document.getElementById("log-coletas");
  if (!snap || typeof snap !== "object" || Array.isArray(snap)) throw new Error("Formato de coleta inválido");
  try { prepararQualidade(snap.itens); }
  catch (erro) {
    console.warn("Não foi possível apresentar a qualidade das fontes:", erro);
    qualidadeContagem.textContent = tr("Dados de qualidade por ficha indisponíveis no snapshot publicado.");
    qualidadeLista.innerHTML = "";
    qualidadeMais.hidden = true;
  }
  if (!snap.geradoEm && !Array.isArray(snap.execucoes)) {
    status.textContent = tr("Nenhuma execução da coleta está registrada.");
    log.innerHTML = "";
    return;
  }

  const execucoes = Array.isArray(snap.execucoes) ? snap.execucoes : [];
  const maisRecente = execucoes[0] || null;
  status.textContent = maisRecente
    ? `${tr(maisRecente.status === "falhou" ? "Última execução publicada falhou" : maisRecente.status === "concluida_com_falhas" ? "Última execução publicada teve consultas sem resposta" : "Última execução publicada")}: ${new Date(maisRecente.concluidaEm).toLocaleString(LOCALE)}.`
    : `${tr("Última coleta registrada")}: ${new Date(snap.geradoEm).toLocaleString(LOCALE)}. ${tr("Esta execução ainda não tem log detalhado.")}`;
  if (snap.geradoEm && Date.now() - new Date(snap.geradoEm).getTime() > 8 * 24 * 60 * 60 * 1000) {
    status.textContent += ` ${tr("A coleta está atrasada; os dados exibidos são da última execução registrada.")}`;
  }
  const linhas = execucoes.length ? execucoes : [{
    concluidaEm: snap.geradoEm,
    status: "sem_log",
    escopo: "desconhecido",
    itensProcessados: null,
    itensNoCatalogo: null,
    consultasSemResposta: null,
  }];
  const rotulos = {
    concluida: tr("Concluída"),
    concluida_com_falhas: tr("Concluída com consultas sem resposta"),
    falhou: tr("Falhou"),
    sem_log: tr("Sem log detalhado"),
  };
  log.innerHTML = linhas.map(x => {
    const data = new Date(x.concluidaEm).toLocaleString(LOCALE);
    const total = x.itensProcessados == null ? "" : ` · ${x.itensProcessados}/${x.itensNoCatalogo ?? "?"} ${tr("itens processados")}`;
    const falhas = x.consultasSemResposta == null ? "" : ` · ${x.consultasSemResposta} ${tr("consultas sem resposta")}`;
    const escopo = x.escopo === "parcial" ? tr("execução parcial") : x.escopo === "catalogo" ? tr("catálogo completo") : "";
    const erro = x.erro ? ` · ${esc(x.erro)}` : "";
    return `<li><time>${esc(data)}</time> · ${esc(rotulos[x.status] || x.status)}${escopo ? ` · ${esc(escopo)}` : ""}${total}${falhas}${erro}</li>`;
  }).join("");
}).catch(erro => {
  console.error("Não foi possível carregar o histórico de coletas:", erro);
  document.getElementById("status-coleta").textContent = tr("Não foi possível carregar o histórico de coletas. Tente novamente ou consulte as execuções no GitHub.");
  document.getElementById("log-coletas").innerHTML = "";
  qualidadeContagem.textContent = tr("Não foi possível carregar os dados de qualidade das fontes.");
  qualidadeLista.innerHTML = "";
  qualidadeMais.hidden = true;
});
