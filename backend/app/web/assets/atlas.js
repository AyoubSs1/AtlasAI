"use strict";

const byId = (id) => document.getElementById(id);
const ui = {
  workspace: document.querySelector(".workspace"),
  menu: byId("menu-button"), scrim: byId("scrim"), history: byId("history-list"),
  historyEmpty: byId("history-empty"), title: byId("page-title"), welcome: byId("welcome"),
  transcript: byId("transcript"), scroll: byId("scroll-window"), composer: byId("composer"),
  question: byId("question"), send: byId("send"), count: byId("character-count"),
  note: byId("composer-note"), server: byId("server-state"), serverLabel: byId("server-label"),
  keyButton: byId("key-button"), keyLabel: byId("key-label"), keyDialog: byId("key-dialog"),
  keyForm: byId("key-form"), keyInput: byId("key-input"), keyError: byId("key-error"),
  keySubmit: byId("key-submit"), keyClear: byId("key-clear"),
};

const examples = {
  customer: "Affiche la fiche du client ",
  sales: "Combien de commandes en mars 2018 ?",
  finance: "Compare les montants des paiements de mars 2018 et avril 2018.",
  document: "Quel est le délai de retour indiqué dans la procédure ?",
};
const domainNames = { customer: "Clients", sales: "Commandes", finance: "Paiements", document: "Documents" };
const statusNames = { partial: "Réponse partielle", clarification: "Précision demandée", unsupported: "Demande hors périmètre" };

let activeThread = { draft: "", turns: [] };
const threads = [activeThread];
let apiKey = "";
let verifiedKey = false;
let pendingKeyAction = null;

function element(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}

function action(label, handler, className = "secondary") {
  const button = element("button", className, label);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

function isPending(thread) {
  return thread.turns.some((turn) => turn.state === "pending");
}

function renderKey() {
  ui.keyButton.dataset.key = apiKey ? "set" : "missing";
  ui.keyLabel.textContent = verifiedKey ? "Clé active" : apiKey ? "Clé renseignée" : "Clé API";
}

function renderComposer() {
  const length = ui.question.value.length;
  const pending = isPending(activeThread);
  ui.send.disabled = pending || !ui.question.value.trim() || length > ui.question.maxLength;
  ui.send.textContent = pending ? "En cours…" : "Envoyer";
  ui.count.hidden = length < 1800;
  ui.count.textContent = `${length} / ${ui.question.maxLength}`;
  ui.note.textContent = apiKey ? "" : "Une clé API est requise pour envoyer une question.";
}

function closeSidebar() {
  ui.workspace.classList.remove("nav-open");
  ui.menu.setAttribute("aria-expanded", "false");
  ui.scrim.hidden = true;
}

function selectThread(thread) {
  activeThread = thread;
  ui.question.value = thread.draft;
  closeSidebar();
  render();
  if (!window.matchMedia("(max-width: 46rem)").matches) ui.question.focus();
}

function newThread() {
  if (!activeThread.turns.length) {
    closeSidebar();
    ui.question.focus();
    return;
  }
  const thread = { draft: "", turns: [] };
  threads.unshift(thread);
  selectThread(thread);
}

function threadTitle(thread) {
  return thread.turns[0].question.replace(/\s+/g, " ");
}

function renderHistory() {
  const conversations = threads.filter((thread) => thread.turns.length);
  ui.historyEmpty.hidden = conversations.length > 0;
  ui.history.replaceChildren(...conversations.map((thread) => {
    const entry = element("li");
    const button = action(threadTitle(thread), () => selectThread(thread), "history-button");
    button.title = button.textContent;
    if (thread === activeThread) button.setAttribute("aria-current", "true");
    entry.append(button);
    return entry;
  }));
}

function assistantMark() {
  const mark = element("span", "brand-mark message-mark");
  mark.setAttribute("aria-hidden", "true");
  mark.append(element("i"), element("i"), element("i"));
  return mark;
}

function appendInline(parent, text) {
  for (const part of text.split(/(\*\*[^*]+\*\*)/g)) {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      parent.append(element("strong", "", part.slice(2, -2)));
    } else {
      parent.append(document.createTextNode(part));
    }
  }
}

function renderAnswer(answer) {
  const wrapper = element("div", "answer");
  for (const block of answer.trim().split(/\n\s*\n/)) {
    const lines = block.split("\n");
    if (lines.every((line) => line.startsWith("- "))) {
      const list = element("ul");
      for (const line of lines) {
        const item = element("li");
        appendInline(item, line.slice(2));
        list.append(item);
      }
      wrapper.append(list);
    } else if (/^\*\*[^*\n]+\*\*$/.test(block)) {
      wrapper.append(element("h3", "", block.slice(2, -2)));
    } else {
      const paragraph = element("p");
      appendInline(paragraph, block);
      wrapper.append(paragraph);
    }
  }
  return wrapper;
}

function renderSources(sources) {
  const details = element("details", "citations");
  const label = sources.length === 1 ? "Voir la source" : `Voir les ${sources.length} sources`;
  const list = element("ol");
  for (const source of sources) {
    const entry = element("li");
    entry.append(element("p", "source-title", `${source.source_name} · ${source.locator}`));
    entry.append(element("blockquote", "", source.quote));
    list.append(entry);
  }
  details.append(element("summary", "", label), list);
  return details;
}

function renderTurn(thread, turn) {
  const entry = element("article", "turn");
  const question = element("p", "user-message", turn.question);
  question.setAttribute("aria-label", "Votre question");
  const message = element("div", "agent-message");
  const heading = element("div", "agent-heading");
  heading.append(assistantMark(), element("span", "", "AtlasAI"));
  message.append(heading);
  entry.append(question, message);

  if (turn.state === "pending") {
    const pending = element("p", "pending");
    pending.append(element("span", "spinner"), element("span", "", "Recherche en cours…"));
    message.append(pending);
    return entry;
  }

  const routes = (turn.result?.routes || []).filter((route) => Object.hasOwn(domainNames, route));
  if (routes.length) {
    const domains = element("ul", "route-list");
    domains.setAttribute("aria-label", "Agents sollicités");
    domains.append(...routes.map((route) => element("li", "", domainNames[route])));
    message.append(domains);
  }
  const status = turn.state === "error" ? "Échec de la demande" : statusNames[turn.result.status];
  if (status) message.append(element("p", "message-status", status));
  const answer = turn.result?.answer || turn.error;
  message.append(renderAnswer(answer));
  if (turn.result?.sources.length) message.append(renderSources(turn.result.sources));

  const controls = element("div", "message-tools");
  if (turn.state === "error") {
    const retry = action("Réessayer", () => ensureKey(() => sendTurn(thread, turn)));
    retry.disabled = isPending(thread);
    controls.append(retry);
    if (turn.requestId) controls.append(element("small", "request-ref", `Référence de requête · ${turn.requestId}`));
  } else if (navigator.clipboard) {
    const copy = action("Copier la réponse", async () => {
      try {
        await navigator.clipboard.writeText(answer);
        copy.textContent = "Réponse copiée";
      } catch {
        copy.textContent = "Copie indisponible";
      }
    });
    controls.append(copy);
  }
  if (controls.childElementCount) message.append(controls);
  return entry;
}

function render() {
  renderHistory();
  renderKey();
  renderComposer();
  const { turns } = activeThread;
  ui.title.textContent = turns.length ? threadTitle(activeThread) : "Assistant AtlasAI";
  ui.welcome.hidden = turns.length > 0;
  ui.transcript.hidden = turns.length === 0;
  ui.transcript.replaceChildren(...turns.map((turn) => renderTurn(activeThread, turn)));
  ui.scroll.scrollTop = turns.length ? ui.scroll.scrollHeight : 0;
}

function setKeyError(message) {
  ui.keyError.textContent = message;
  ui.keyError.hidden = !message;
}

function openKeyDialog(proceed = null) {
  pendingKeyAction = proceed;
  ui.keyInput.value = "";
  ui.keyClear.hidden = !apiKey;
  ui.keySubmit.textContent = proceed ? "Enregistrer et envoyer" : "Enregistrer la clé";
  setKeyError("");
  ui.keyDialog.showModal();
  ui.keyInput.focus();
}

function ensureKey(proceed) {
  if (apiKey) proceed();
  else openKeyDialog(proceed);
}

function refreshThread(thread) {
  if (thread === activeThread) render();
  else renderHistory();
}

async function sendTurn(thread, turn) {
  if (isPending(thread)) return;
  const key = apiKey;
  const position = thread.turns.indexOf(turn);
  const earlier = position < 0 ? thread.turns : thread.turns.slice(0, position);
  const history = earlier.filter((item) => item.state === "result").slice(-6).map((item) => item.question);
  if (position < 0) thread.turns.push(turn);
  Object.assign(turn, { state: "pending", error: "", result: null, requestId: "" });
  refreshThread(thread);

  try {
    const response = await fetch("/api/v1/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
      body: JSON.stringify({ question: turn.question, history }),
    });
    turn.requestId = response.headers.get("X-Request-ID") || "";
    if (response.status === 401) {
      if (apiKey === key) {
        apiKey = "";
        verifiedKey = false;
      }
      throw new Error("La clé API a été refusée. Vérifiez votre clé AtlasAI puis réessayez.");
    }
    const result = await response.json();
    if (!response.ok) throw new Error(result.answer || "AtlasAI n’a pas pu traiter cette question. Réessayez.");
    if (typeof result.answer !== "string" || !Array.isArray(result.routes) || !Array.isArray(result.sources)) {
      throw new Error("AtlasAI a retourné une réponse incomplète. Réessayez.");
    }
    if (apiKey === key) verifiedKey = true;
    Object.assign(turn, { result, state: "result" });
  } catch (error) {
    turn.state = "error";
    turn.error = error instanceof TypeError || error instanceof SyntaxError
      ? "Connexion à AtlasAI indisponible. Vérifiez que le serveur répond puis réessayez."
      : error.message;
  } finally {
    renderKey();
    refreshThread(thread);
  }
}

ui.menu.addEventListener("click", () => {
  const opened = ui.workspace.classList.toggle("nav-open");
  ui.menu.setAttribute("aria-expanded", String(opened));
  ui.scrim.hidden = !opened;
  if (opened) byId("new-chat").focus();
});
ui.scrim.addEventListener("click", () => { closeSidebar(); ui.menu.focus(); });
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !ui.keyDialog.open && ui.workspace.classList.contains("nav-open")) {
    closeSidebar();
    ui.menu.focus();
  }
});

byId("new-chat").addEventListener("click", newThread);
document.querySelectorAll(".example").forEach((button) => {
  button.addEventListener("click", () => {
    activeThread.draft = examples[button.dataset.domain];
    ui.question.value = activeThread.draft;
    renderComposer();
    ui.question.focus();
    ui.question.setSelectionRange(ui.question.value.length, ui.question.value.length);
  });
});

ui.question.addEventListener("input", () => {
  activeThread.draft = ui.question.value;
  renderComposer();
});
ui.question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!ui.send.disabled) ui.composer.requestSubmit();
  }
});
ui.composer.addEventListener("submit", (event) => {
  event.preventDefault();
  if (ui.send.disabled) return;
  const question = ui.question.value.trim();
  const thread = activeThread;
  ensureKey(() => {
    thread.draft = "";
    if (thread === activeThread) ui.question.value = "";
    sendTurn(thread, { question });
  });
});

ui.keyButton.addEventListener("click", () => openKeyDialog());
byId("key-close").addEventListener("click", () => ui.keyDialog.close());
ui.keyDialog.addEventListener("close", () => { pendingKeyAction = null; ui.keyInput.value = ""; });
ui.keyClear.addEventListener("click", () => {
  apiKey = "";
  verifiedKey = false;
  ui.keyDialog.close();
  renderKey();
  renderComposer();
});
ui.keyForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = ui.keyInput.value.trim();
  if (!/^[A-Za-z0-9_-]{32,}$/.test(value)) {
    setKeyError("Utilisez la clé AtlasAI, composée d’au moins 32 caractères.");
    return;
  }
  const proceed = pendingKeyAction;
  apiKey = value;
  verifiedKey = false;
  ui.keyDialog.close();
  renderKey();
  renderComposer();
  if (proceed) {
    proceed();
    ui.question.focus();
  }
});

async function checkServer() {
  try {
    const response = await fetch("/ready", { cache: "no-store", signal: AbortSignal.timeout(4000) });
    ui.server.dataset.state = response.ok ? "ready" : "unavailable";
    ui.serverLabel.textContent = response.ok ? "API disponible" : "API à configurer";
  } catch {
    ui.server.dataset.state = "unavailable";
    ui.serverLabel.textContent = "API indisponible";
  }
}

render();
checkServer();
