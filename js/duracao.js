montarLayout();
const linhasD = Object.entries(FARMACO).sort((a, b) => (b[1].h ?? -1) - (a[1].h ?? -1));
const itensDur = linhasD.map(([s, f]) => {
  const p = porSlug(s), marcas = p ? marcasDe(p) : [];
  return { s, f, marcas, busca: semAcento((nomeDe(s) + " " + marcas.join(" ")).toLowerCase()) };
});
function filtrarDuracao() {
  const q = semAcento(document.getElementById("filtro-dur").value.trim().toLowerCase());
  const itens = itensDur.filter(i => i.busca.includes(q));
  document.getElementById("tab-dur").innerHTML = itens.map(({ s, f, marcas }) => {
    const marca = q && marcas.find(m => semAcento(m.toLowerCase()).includes(q));
    const rotulo = marca ? ` <small class="marcas">💊 ${esc(marca)}</small>` : marcasPep(s, 2);
    return `<tr><td>${linkPep(s)}${rotulo}</td><td>${esc(f.txt)}</td><td class="col-barra">${barraMeiaVida(f.h)}</td><td>${esc(f.arm)}</td></tr>`;
  }).join("");
  document.getElementById("dur-contagem").textContent = itens.length ? `${itens.length} de ${itensDur.length} itens com dados` : "Nenhum item com dados encontrado. Consulte a bula.";
}
document.getElementById("filtro-dur").addEventListener("input", filtrarDuracao);
filtrarDuracao();
