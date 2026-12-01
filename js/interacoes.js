montarLayout();
const ord = { alta: 0, media: 1, baixa: 2 };
document.getElementById("lista-int").innerHTML = [...INTERACOES].sort((a, b) => ord[a.g] - ord[b.g]).map(i => `<article class="boas g-${i.g}"><h3>${esc(i.com)} <span class="via-tag">${GRAV[i.g]}</span></h3><p>${esc(i.o)}</p><p><b>${tr("Substâncias:")}</b> ${i.peps.map(linkPep).join(" · ")}</p></article>`).join("");
document.getElementById("lista-cond").innerHTML = CONDICOES.map(c => `<article class="boas"><h3>${esc(c.cond)}</h3><p>${esc(c.o)}</p><p><b>${tr("Substâncias:")}</b> ${c.peps.map(linkPep).join(" · ")}</p></article>`).join("");
const A = combo(document.getElementById("va"), "Primeira substância", () => checarPar()), B = combo(document.getElementById("vb"), "Segunda substância", () => checarPar()), R = document.getElementById("vres");
const ATC_DE = {};
if (typeof MEDICAMENTOS !== "undefined") MEDICAMENTOS.itens.forEach(i => { if (i.a) ATC_DE[i.f || slug(i.n)] = i.a; });
function checarPar() {
  const a = A.value, b = B.value;
  if (!a || !b) { R.innerHTML = ""; return; }
  if (a === b) { R.innerHTML = "<p>Escolha dois itens diferentes.</p>"; return; }
  const ca = ATC_DE[a], cb = ATC_DE[b];
  const classe = ca && cb && ca.slice(0, 3) === cb.slice(0, 3)
    ? `<p>💊 <b>Mesma classe terapêutica:</b> ${esc(MEDICAMENTOS.atc2[ca.slice(0, 3)] || ca.slice(0, 3))}${ca.slice(0, 5) === cb.slice(0, 5) ? " (mesmo subgrupo químico)" : ""}. Itens da mesma classe podem somar efeitos e riscos; a decisão de usar juntos é do seu médico.</p>` : "";
  const ka = alvosDe(a).map(([k]) => k), kb = alvosDe(b).map(([k]) => k);
  const comuns = ka.filter(k => kb.includes(k));
  const opos = [];
  ka.forEach(k => (ALVOS[k].opoe || []).forEach(([o, n]) => { if (kb.includes(o)) opos.push([k, o, n]); }));
  kb.forEach(k => (ALVOS[k].opoe || []).forEach(([o, n]) => { if (ka.includes(o) && !opos.some(x => x[0] === o && x[1] === k)) opos.push([k, o, n]); }));
  const na = nomeDe(a), nb = nomeDe(b);
  R.innerHTML = `<h3>${esc(na)} + ${esc(nb)}</h3>` +
    (comuns.length ? `<p>⚠️ <b>Agem no mesmo alvo:</b> ${comuns.map(k => `<a href="alvo.html?a=${k}">${esc(ALVOS[k].nome)}</a>`).join(", ")}. Os efeitos e riscos podem se somar.</p>` : "<p>Não encontramos alvo em comum no nosso cadastro.</p>") +
    (opos.length ? `<p>↔️ <b>Alvos com efeito contrário:</b></p><ul>${opos.map(([x, y, n]) => `<li>${esc(ALVOS[x].nome)} × ${esc(ALVOS[y].nome)} — ${esc(n)}</li>`).join("")}</ul>` : "") +
    classe +
    (ITENS.some(i => (i.s === a || i.s === b) && i.med) ? `<p>💊 <b>Atenção:</b> inclui medicamento. Não combine, troque ou suspenda nada sem orientação do seu médico ou farmacêutico; a bula e a prescrição valem mais que este resumo.</p>` : "") +
    `<p><small>Esta comparação usa apenas os alvos cadastrados e, quando disponível, a classe terapêutica. Não verifica todas as interações. A ausência de alerta não significa que a combinação seja segura. Isto não é recomendação de combinar produtos; consulte um profissional.</small></p>`;
}

