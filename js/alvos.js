montarLayout();
const lista = document.getElementById("lista-alvos");
function substanciaAlvo(s, filtro) {
  const p = porSlug(s), marcas = p ? marcasDe(p) : [];
  const encontrada = filtro && marcas.find(m => semAcento(m.toLowerCase()).includes(filtro));
  const exemplos = encontrada ? [encontrada, ...marcas.filter(m => m !== encontrada)].slice(0, 2) : marcas.slice(0, 2);
  const resumo = exemplos.map(esc).join(", ");
  const comerciais = marcas.length > 2
    ? `<details class="alvo-marcas"><summary>${tr("Nomes comerciais")} (${marcas.length}): ${resumo}…</summary><span>${marcas.map(esc).join(", ")}</span></details>`
    : `<span class="alvo-marcas">${tr("Nomes comerciais")}: ${resumo || tr("nenhum cadastrado")}</span>`;
  return `<li><span class="alvo-substancia">${linkPep(s)}</span>${comerciais}</li>`;
}
function desenhar(filtro = "") {
  const f = semAcento(filtro.trim().toLowerCase());
  const itens = Object.entries(ALVOS).filter(([, a]) => semAcento((a.nome + " " + a.tipo + " " + a.oque + " " + a.peps.map(s => nomeDe(s) + " " + (porSlug(s) ? marcasDe(porSlug(s)).join(" ") : "")).join(" ")).toLowerCase()).includes(f));
  lista.innerHTML = itens.map(([k, a]) => `<article class="boas card-alvo"><h3><a href="alvo.html?a=${k}">${esc(a.nome)}</a></h3><p><span class="tag">${esc(a.tipo)}</span></p><p>${esc(a.oque)}</p>${a.peps.length ? `<p><b>${tr("Substâncias e nomes comerciais")}</b></p><ul class="alvo-substancias">${a.peps.map(s => substanciaAlvo(s, f)).join("")}</ul>` : ""}</article>`).join("") || "<p>Nada encontrado.</p>";
}
document.getElementById("filtro-alvo").addEventListener("input", e => desenhar(e.target.value));
desenhar();
const pares = [];
Object.entries(ALVOS).forEach(([k, a]) => (a.opoe || []).forEach(([o, nota]) => { if (ALVOS[o] && !pares.some(([x, y]) => x === o && y === k)) pares.push([k, o, nota]); }));
document.getElementById("opostos").innerHTML = pares.map(([a, b, n]) => `<li><a href="alvo.html?a=${a}">${esc(ALVOS[a].nome)}</a> ⇄ <a href="alvo.html?a=${b}">${esc(ALVOS[b].nome)}</a> — ${esc(n)}</li>`).join("");
const contagem = {};
Object.values(ALVOS).forEach(a => a.peps.forEach(s => { contagem[s] = (contagem[s] || 0) + 1; }));
document.getElementById("multialvo").innerHTML = Object.entries(contagem).filter(([, n]) => n > 1).sort((a, b) => b[1] - a[1]).map(([s, n]) => `<li>${linkPep(s)} — ${n} alvos: ${alvosDe(s).map(([k, a]) => `<a href="alvo.html?a=${k}">${esc(a.nome)}</a>`).join(", ")}</li>`).join("");
