montarLayout();
const q = (new URLSearchParams(location.search).get("q") || "").trim();
const campo = document.getElementById("q");
campo.value = q;
const norm = s => semAcento(String(s).toLowerCase());
const semTags = h => h.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
const trecho = (t, ws) => {
  const n = norm(t), i = Math.max(0, Math.min(...ws.map(w => n.indexOf(w)).filter(x => x >= 0)));
  return (i > 40 ? "…" : "") + t.slice(Math.max(0, i - 40), i + 140) + (t.length > i + 140 ? "…" : "");
};

function buscar(texto) {
  const ws = norm(texto).split(/\s+/).filter(Boolean);
  const so = s => s.replace(/[^a-z0-9]/g, "");
  const bate = campos => { const n = norm(campos.join(" ")), c = so(n); return ws.every(w => n.includes(w) || (so(w).length > 2 && c.includes(so(w)))); };
  const hits = PEPTIDES.filter(p => bate([p.nome, nomeExibicao(p), p.categoria, p.fase, p.status, p.mecanismo, p.oQueFaz, p.beneficios, p.riscos]) || casaBusca(p, texto, false));
  const grupos = new Map();
  hits.forEach(p => {
    const id = identidadeConfirmada(p);
    const identidade = id ? porSlug(id) : null;
    const principal = identidade || (p._grupoAtivo ? porSlug(p._grupoAtivo) || p : p);
    grupos.set(slug(principal.nome), principal);
  });
  return {
    ws,
    peptideos: [...grupos.values()],
    glossario: GLOSSARIO.filter(g => bate([g.termo, g.def])),
    licoes: LICOES.filter(l => bate([l.titulo, semTags(l.html)])),
    alegacoes: ALEGACOES.filter(a => bate([a.texto, a.explicacao])),
    mecanismos: MECANISMOS.filter(m => bate([m.nome, m.desc, m.alvo, m.peptideos.join(" ")])),
  };
}

function secao(titulo, itens) {
  return itens.length ? `<section class="boas"><h2>${titulo} (${itens.length})</h2><ul class="res-busca">${itens.join("")}</ul></section>` : "";
}

if (q.length < 2) {
  document.getElementById("resumo").textContent = "Digite pelo menos 2 letras para buscar.";
} else {
  const r = buscar(q);
  const total = r.peptideos.length + r.glossario.length + r.licoes.length + r.alegacoes.length + r.mecanismos.length;
  document.getElementById("resumo").textContent = `${total} resultado(s) para “${q}”`;
  const vazio = `<p>${tr("Nenhum resultado. Tente outro termo (por exemplo, o nome da substância ou da condição).")}</p><p><small>${tr("Dicas: confira a grafia, use só uma palavra ou busque pelo nome comercial.")}</small></p><p><a class="btn" href="index.html">${tr("Ver o catálogo completo")}</a></p>`;
  const html = total ? [
    secao(tr("Substâncias"), r.peptideos.slice(0, 60).map(p => {
      const marca = marcaPesquisada(p, q);
      return `<li><a href="${urlPeptideo(p.nome)}">${esc(nomeExibicao(p))}</a> <span class="tag ${faseClasse(p.fase)}">${esc(p.fase)}</span>${marca ? `<br><small>${tr(marca.aproximada ? "Possível nome comercial" : "Nome comercial pesquisado")}: <b>${esc(marca.nome)}</b>. ${tr("Confira o produto e a apresentação.")}</small>` : ""}${marcasDe(p).length ? `<br><small>${tr("Nomes comerciais")}: ${esc(marcasDe(p).slice(0, 6).join(", "))}</small>` : ""}${p.combo ? `<br><small>💊+💊 <b>${tr("Associação")}</b>: ${esc(p.combo.map(s => porSlug(s)?.nome).filter(Boolean).concat(p.outrosAtivos).join(" + "))}</small>` : ""}<br><small>${esc(p.oQueFaz)}</small>${htmlFormasBusca(p)}</li>`;
    })),
    secao("Glossário", r.glossario.map(g => `<li><a href="termo.html?t=${slug(g.termo)}"><b>${esc(g.termo)}</b></a><br><small>${esc(trecho(g.def, r.ws))}</small></li>`)),
    secao("Lições", r.licoes.map(l => `<li><a href="aprender.html">${esc(l.titulo)}</a><br><small>${esc(trecho(semTags(l.html), r.ws))}</small></li>`)),
    secao("Alegações", r.alegacoes.map(a => `<li><a href="alegacoes.html#${a.id}">${esc(a.texto)}</a> — <small>${esc(VEREDITOS[a.veredito].rotulo)}</small></li>`)),
    secao("Mecanismos", r.mecanismos.map(m => `<li><a href="mecanismos.html#${m.id}">${esc(m.nome)}</a><br><small>${esc(m.desc)}</small></li>`)),
  ].join("") : vazio;
  document.getElementById("resultados").innerHTML = html;
}