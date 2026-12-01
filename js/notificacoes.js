/* Notificações locais, push opcional com agenda mínima ou arquivo .ics. */
const CH_NOTIF = "notif_ativas_v1", CH_NOTIF_ENVIADAS = "notif_enviadas_v1";
const CH_PUSH_ATIVA = "push_cloud_ativa_v1";
const META_PUSH_API = document.querySelector('meta[name="push-api"]')?.content.trim() || "";
let API_PUSH = "", erroConfigPush = "";
if (META_PUSH_API) {
  try {
    const url = new URL(META_PUSH_API);
    if (url.protocol !== "https:" || !url.hostname || url.username || url.password
        || !["", "/"].includes(url.pathname) || url.search || url.hash) throw new Error();
    API_PUSH = url.origin;
  } catch {
    erroConfigPush = "A URL do Worker de notificações está inválida.";
  }
}
const HORA_PERIODO = { "Ao acordar": "07:00", "Em jejum": "07:00", "Manhã": "09:00", "Com refeição": "12:30", "Tarde": "15:00", "Noite": "20:00", "Antes de dormir": "22:00" };
const notifSuportada = "Notification" in window;
const notifAtiva = () => notifSuportada && Notification.permission === "granted" && localStorage.getItem(CH_NOTIF) === "1";
const pushAtivo = () => localStorage.getItem(CH_PUSH_ATIVA) === "1";
const isoLocal = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/* Horários (HH:MM) das aplicações de um protocolo em uma data; vazio quando não há horário cadastrado. */
function horariosDoDia(x, iso) {
  if (x.status !== "ativo" || !dataProgramada(x, iso)) return [];
  const n = doseDiariaProgramada(x);
  if (n > 1) {
    const h = x.horariosDia?.length ? x.horariosDia : [x.horaPrimeira, x.horaSegunda].filter(Boolean);
    return h.length === n ? h : [];
  }
  const h = /^\d{2}:\d{2}$/.test(x.hora) ? x.hora : HORA_PERIODO[x.hora];
  return h ? [h] : [];
}
function agendaProxima(dias) {
  const out = [], base = new Date();
  base.setHours(12, 0, 0, 0);
  const protocolos = lerProtocolos();
  for (let i = 0; i < dias; i++) {
    const d = new Date(base); d.setDate(d.getDate() + i);
    const iso = isoLocal(d);
    protocolos.forEach(x => horariosDoDia(x, iso).forEach((hora, indice) => {
      const [h, m] = hora.split(":").map(Number);
      out.push({ x, iso, hora, indice, quando: new Date(d.getFullYear(), d.getMonth(), d.getDate(), h, m).getTime(), chave: `${x.id}|${iso}|${hora}` });
    }));
  }
  return out.sort((a, b) => a.quando - b.quando);
}
const textoAplicacao = ev => `${ev.x.nome}${ev.x.dose ? " · " + ev.x.dose + " " + ev.x.unid : ""} · ${ev.hora}`;
const lerEnviadas = () => { try { return JSON.parse(localStorage.getItem(CH_NOTIF_ENVIADAS)) || []; } catch { return []; } };

async function requisicaoPush(caminho, opcoes = {}) {
  const cabecalhos = new Headers(opcoes.headers || {});
  if (opcoes.body) cabecalhos.set("Content-Type", "application/json");
  const resposta = await fetch(`${API_PUSH}${caminho}`, { ...opcoes, headers: cabecalhos, cache: "no-store" });
  let corpo;
  try { corpo = await resposta.json(); }
  catch { throw new Error("O Worker retornou uma resposta inválida."); }
  if (!resposta.ok) throw new Error(corpo.error || `O Worker respondeu com HTTP ${resposta.status}.`);
  return corpo;
}

function decodificarChavePush(chave) {
  const base64 = chave.replace(/-/g, "+").replace(/_/g, "/");
  const binario = atob(base64 + "=".repeat((4 - base64.length % 4) % 4));
  const bytes = Uint8Array.from(binario, letra => letra.charCodeAt(0));
  if (bytes.length !== 65 || bytes[0] !== 4) throw new Error("Chave pública VAPID inválida.");
  return bytes;
}

function mesmosBytes(a, b) {
  if (!a || a.byteLength !== b.byteLength) return false;
  const atual = new Uint8Array(a);
  return atual.every((valor, indice) => valor === b[indice]);
}

async function chavePublicaPush() {
  const dados = await requisicaoPush("/vapid-public-key");
  if (typeof dados.publicKey !== "string") throw new Error("O Worker não forneceu uma chave pública VAPID.");
  return decodificarChavePush(dados.publicKey);
}

function horariosPush() {
  return [...new Set(agendaProxima(30)
    .map(evento => evento.quando)
    .filter(quando => Number.isSafeInteger(quando) && quando > Date.now()))];
}

let sincronizandoPush;
async function sincronizarAgendaPush() {
  if (!pushAtivo()) return "";
  if (sincronizandoPush) return sincronizandoPush;
  sincronizandoPush = (async () => {
    const registro = await navigator.serviceWorker.ready;
    const inscricao = await registro.pushManager.getSubscription();
    if (!inscricao) {
      localStorage.setItem(CH_PUSH_ATIVA, "0");
      throw new Error("A inscrição push deste navegador não existe mais. Ative os lembretes novamente.");
    }
    const dados = await requisicaoPush("/schedule", {
      method: "POST",
      body: JSON.stringify({ subscription: inscricao.toJSON(), times: horariosPush() }),
    });
    const expira = new Date(dados.expiresAt);
    if (Number.isNaN(expira.getTime())) throw new Error("O Worker não confirmou a validade da agenda.");
    return `Agenda de horários sincronizada; os dados expiram em ${expira.toLocaleString("pt-BR")}.`;
  })();
  try { return await sincronizandoPush; }
  finally { sincronizandoPush = null; }
}

async function ativarPush() {
  if (!API_PUSH) throw new Error(erroConfigPush || "O Worker de notificações ainda não foi configurado.");
  if (!notifSuportada || !("serviceWorker" in navigator) || !("PushManager" in window)) {
    throw new Error("Este navegador não oferece Web Push.");
  }
  const permissao = Notification.permission === "granted"
    ? "granted"
    : await Notification.requestPermission();
  if (permissao !== "granted") throw new Error("A permissão para notificações não foi concedida.");

  const chave = await chavePublicaPush();
  const registro = await navigator.serviceWorker.ready;
  let inscricao = await registro.pushManager.getSubscription();
  if (inscricao && !mesmosBytes(inscricao.options.applicationServerKey, chave)) {
    await requisicaoPush("/schedule", {
      method: "DELETE",
      body: JSON.stringify({ subscription: inscricao.toJSON() }),
    });
    localStorage.setItem(CH_PUSH_ATIVA, "0");
    if (!await inscricao.unsubscribe()) throw new Error("Não foi possível substituir a inscrição push antiga.");
    inscricao = null;
  }
  if (!inscricao) {
    inscricao = await registro.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: chave,
    });
  }

  const dados = await requisicaoPush("/schedule", {
    method: "POST",
    body: JSON.stringify({ subscription: inscricao.toJSON(), times: horariosPush() }),
  });
  const expira = new Date(dados.expiresAt);
  if (Number.isNaN(expira.getTime())) throw new Error("O Worker não confirmou a validade da agenda.");
  localStorage.setItem(CH_PUSH_ATIVA, "1");
  const canceladas = await cancelarAgendadas();
  return `Lembretes com app fechado ativados até ${expira.toLocaleString("pt-BR")}. A notificação não inclui nomes nem doses.${canceladas ? "" : " Não foi possível cancelar todos os lembretes locais já agendados."}`;
}

async function desativarPush() {
  const registro = await navigator.serviceWorker.ready;
  const inscricao = await registro.pushManager.getSubscription();
  let cancelada = true;
  if (inscricao) {
    await requisicaoPush("/schedule", {
      method: "DELETE",
      body: JSON.stringify({ subscription: inscricao.toJSON() }),
    });
    cancelada = await inscricao.unsubscribe();
  }
  localStorage.setItem(CH_PUSH_ATIVA, "0");
  await cancelarAgendadas();
  if (notifAtiva()) {
    verificarNotificacoes();
    agendarFuturas();
  }
  return inscricao
    ? `Lembretes com app fechado desativados e agenda removida do servidor.${cancelada ? "" : " O navegador não confirmou o cancelamento local da inscrição."}`
    : "A inscrição não existe mais neste navegador; os dados remotos expiram em até 30 dias.";
}

async function mostrarNotificacao(titulo, opcoes) {
  const op = { icon: "icons/icon-192.png", badge: "icons/icon-192.png", lang: "pt-BR", data: { url: "meus-protocolos.html" }, ...opcoes };
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    if (reg?.active) return await reg.showNotification(titulo, op);
  } catch (erro) { console.warn("Notificação pelo service worker indisponível; tentando diretamente:", erro); }
  return new Notification(titulo, op);
}
function erroNotificacao(erro) {
  console.error("Não foi possível enviar ou agendar notificações:", erro);
  const msg = document.getElementById("notif-msg");
  if (msg) msg.textContent = `Não foi possível enviar ou agendar a notificação. ${erro?.message || "Confira as permissões e use outra forma de lembrete."}`;
}
let verificandoNotificacoes = false;
async function verificarNotificacoes() {
  if (!notifAtiva() || pushAtivo() || verificandoNotificacoes) return;
  verificandoNotificacoes = true;
  try {
    const agora = Date.now(), enviadas = lerEnviadas();
    for (const ev of agendaProxima(1)) {
      if (ev.quando > agora || agora - ev.quando > 30 * 60e3 || enviadas.includes(ev.chave)) continue;
      const feitas = (ev.x.tomadas || []).filter(d => d === ev.iso).length;
      if (ev.indice < feitas) continue;
      await mostrarNotificacao("💉 Hora da aplicação", { body: textoAplicacao(ev), tag: ev.chave });
      enviadas.push(ev.chave);
      localStorage.setItem(CH_NOTIF_ENVIADAS, JSON.stringify(enviadas.slice(-300)));
    }
  } catch (erro) { erroNotificacao(erro); }
  finally { verificandoNotificacoes = false; }
}
/* Onde houver suporte, deixa as próximas 48 h agendadas no sistema, para avisar com o app fechado. */
async function cancelarAgendadas() {
  try {
    const reg = await navigator.serviceWorker.ready;
    (await reg.getNotifications({ includeTriggered: false })).forEach(n => n.close());
    return true;
  } catch (erro) {
    console.warn("Não foi possível cancelar os lembretes já agendados neste aparelho:", erro);
    return false;
  }
}

async function agendarFuturas() {
  if (!notifAtiva() || pushAtivo() || !("showTrigger" in Notification.prototype) || typeof TimestampTrigger === "undefined") return;
  try {
    const reg = await navigator.serviceWorker.ready;
    await cancelarAgendadas();
    await Promise.all(agendaProxima(2).filter(ev => ev.quando > Date.now()).map(ev =>
      reg.showNotification("💉 Hora da aplicação", { body: textoAplicacao(ev), tag: ev.chave, icon: "icons/icon-192.png", lang: "pt-BR", data: { url: "meus-protocolos.html" }, showTrigger: new TimestampTrigger(ev.quando) })));
  } catch (erro) { erroNotificacao(erro); }
}

function baixarAgendaICS() {
  const esc = t => String(t).replace(/[\\;,]/g, m => "\\" + m).replace(/\n/g, "\\n");
  const fmt = t => { const d = new Date(t); return `${isoLocal(d).replace(/-/g, "")}T${String(d.getHours()).padStart(2, "0")}${String(d.getMinutes()).padStart(2, "0")}00`; };
  const carimbo = new Date().toISOString().replace(/[-:]|\.\d+/g, "");
  const linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Guia de Peptideos//Meus protocolos//PT", "CALSCALE:GREGORIAN"];
  const eventos = agendaProxima(60);
  eventos.forEach(ev => linhas.push("BEGIN:VEVENT", `UID:${ev.chave.replace(/\|/g, "-")}@guiapeptideos`, `DTSTAMP:${carimbo}`, `DTSTART:${fmt(ev.quando)}`, `DTEND:${fmt(ev.quando + 15 * 60e3)}`,
    `SUMMARY:${esc("Aplicação: " + ev.x.nome)}`, `DESCRIPTION:${esc(textoAplicacao(ev) + "\nLembrete pessoal do Guia de Peptídeos. Não é prescrição.")}`,
    "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc("Aplicação: " + ev.x.nome)}`, "TRIGGER:PT0S", "END:VALARM", "END:VEVENT"));
  linhas.push("END:VCALENDAR");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([linhas.join("\r\n")], { type: "text/calendar;charset=utf-8" }));
  a.download = "agenda-protocolos.ics";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  return eventos.length;
}

function montarPainelNotificacoes() {
  const alvo = document.getElementById("acomp-semanal");
  if (!alvo || document.getElementById("notif-painel")) return;
  const sec = document.createElement("section");
  sec.id = "notif-painel"; sec.className = "boas";
  alvo.before(sec);
  const desenhar = msg => {
    const semHora = lerProtocolos().filter(x => x.status === "ativo" && x.freq !== "Se necessário" && !horariosDoDia({ ...x, inicio: "2000-01-01", fim: "", diasSemana: [0, 1, 2, 3, 4, 5, 6] }, "2030-01-01").length).length;
    const estado = !notifSuportada ? "Este navegador não oferece notificações." : Notification.permission === "denied" ? "Bloqueadas no navegador. Libere nas configurações do site para usar." : notifAtiva() && pushAtivo() ? "Notificações locais ficam suspensas enquanto o push está ativo." : notifAtiva() ? "Ativadas neste aparelho." : "Desativadas.";
    const estadoPush = erroConfigPush || (!API_PUSH
      ? "Push com o app fechado ainda não está configurado."
      : !("serviceWorker" in navigator) || !("PushManager" in window)
        ? "Este navegador não oferece Web Push."
        : pushAtivo()
          ? "Ativado; a agenda será renovada quando o app for aberto."
          : "Desativado; nenhum horário é enviado ao servidor.");
    const pushPodeAtivar = Boolean(API_PUSH && notifSuportada && "serviceWorker" in navigator
      && "PushManager" in window && (pushAtivo() || Notification.permission !== "denied"));
    sec.innerHTML = `<h3>🔔 Notificações de aplicação</h3>
      <p>${estado} Os avisos usam o horário cadastrado de cada protocolo ativo (períodos como “Manhã” usam um horário aproximado).${semHora ? ` ${semHora} protocolo(s) sem horário não geram aviso.` : ""}</p>
      <p><small>A entrega depende das permissões, do navegador e do aparelho e não é garantida, mesmo com o site aberto. Com o app fechado, o suporte é limitado. A agenda abaixo precisa ser importada em um calendário e os alertas conferidos nele. Use também outra forma de lembrete confiável. Isto não é prescrição nem confirma uma aplicação.</small></p>
      <p><button type="button" class="btn" id="notif-alternar" ${notifSuportada && Notification.permission !== "denied" ? "" : "disabled"}>${notifAtiva() ? "Desativar notificações" : "Ativar notificações"}</button>
      <button type="button" class="btn btn-sec" id="notif-teste" ${notifAtiva() ? "" : "disabled"}>Enviar teste</button>
      <button type="button" class="btn btn-sec" id="notif-ics">📅 Baixar agenda (.ics)</button></p>
      <p><b>Lembretes com o app fechado:</b> ${estadoPush}</p>
      <p><small>Disponíveis após configurar o Worker. Se ativados, a inscrição do navegador e somente os horários futuros (instantes UTC, sem nomes de substâncias nem doses) são enviados ao Cloudflare e removidos em até 30 dias da última sincronização. A mensagem push é genérica; abrir o app renova a agenda. Alterações de fuso horário passam a valer após abrir o app.</small></p>
      <p><button type="button" class="btn btn-sec" id="notif-push" ${pushPodeAtivar ? "" : "disabled"}>${pushAtivo() ? "Desativar lembretes com app fechado" : "Ativar lembretes com app fechado"}</button></p>
      <p id="notif-msg" role="status"><small>${msg || ""}</small></p>`;
    sec.querySelector("#notif-alternar").onclick = async () => {
      if (notifAtiva()) { localStorage.setItem(CH_NOTIF, "0"); cancelarAgendadas(); return desenhar("Notificações desativadas."); }
      const r = Notification.permission === "granted" ? "granted" : await Notification.requestPermission();
      if (r === "granted") { localStorage.setItem(CH_NOTIF, "1"); verificarNotificacoes(); agendarFuturas(); desenhar("Notificações ativadas."); } else desenhar("Permissão não concedida.");
    };
    sec.querySelector("#notif-teste").onclick = async () => {
      try {
        await mostrarNotificacao("💉 Teste de notificação", { body: "Este teste não garante a entrega dos próximos lembretes.", tag: "teste" });
        sec.querySelector("#notif-msg").textContent = "Teste solicitado. A entrega de lembretes futuros não é garantida.";
      } catch (erro) { erroNotificacao(erro); }
    };
    sec.querySelector("#notif-push").onclick = async () => {
      try {
        const mensagem = pushAtivo() ? await desativarPush() : await ativarPush();
        desenhar(mensagem);
      } catch (erro) { erroNotificacao(erro); }
    };
    sec.querySelector("#notif-ics").onclick = () => { const n = baixarAgendaICS(); desenhar(n ? `Agenda com ${n} aplicações dos próximos 60 dias baixada. Abra o arquivo para importar no calendário.` : "Nenhuma aplicação com horário nos próximos 60 dias."); };
  };
  desenhar();
}

if (notifSuportada) {
  setInterval(verificarNotificacoes, 30e3);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      verificarNotificacoes();
      if (pushAtivo()) sincronizarAgendaPush().catch(erroNotificacao);
    }
  });
  verificarNotificacoes();
  agendarFuturas();
}
montarPainelNotificacoes();
let temporizadorSyncPush;
window.addEventListener("guiapeptideos:protocolos-salvos", () => {
  if (!pushAtivo()) return;
  clearTimeout(temporizadorSyncPush);
  temporizadorSyncPush = setTimeout(() => sincronizarAgendaPush().catch(erroNotificacao), 1000);
});
if (pushAtivo() && API_PUSH && "serviceWorker" in navigator && "PushManager" in window) {
  sincronizarAgendaPush().catch(erroNotificacao);
  setInterval(() => sincronizarAgendaPush().catch(erroNotificacao), 12 * 60 * 60 * 1000);
}
