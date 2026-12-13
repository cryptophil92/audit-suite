"use strict";

const text = (value, fallback = "-") =>
  value === undefined || value === null || value === "" ? fallback : String(value);

const arrayOf = (value) => (Array.isArray(value) ? value : []);

function clearElement(element) {
  element.replaceChildren();
  return element;
}

function appendTextElement(parent, tagName, value, options = {}) {
  const element = document.createElement(tagName);
  element.textContent = text(value);
  if (options.className) {
    element.className = options.className;
  }
  if (options.colSpan) {
    element.colSpan = options.colSpan;
  }
  parent.appendChild(element);
  return element;
}

function appendTableRow(tbody, values) {
  const row = document.createElement("tr");
  for (const value of values) {
    appendTextElement(row, "td", value);
  }
  tbody.appendChild(row);
  return row;
}

function renderMessageRow(tbody, message, options = {}) {
  clearElement(tbody);
  const row = document.createElement("tr");
  appendTextElement(row, "td", message, {
    className: options.className || "",
    colSpan: options.colSpan || 3,
  });
  tbody.appendChild(row);
}

function renderMessageBlock(container, message, className = "") {
  clearElement(container);
  appendTextElement(container, "p", message, { className });
}

const runIdPattern = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const reportKinds = new Set(["private", "shareable", "technical"]);


function asObject(value) {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value
    : {};
}

function numberOf(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function countLabel(value, singular, plural = `${singular}s`) {
  const count = numberOf(value);
  return `${count} ${count === 1 ? singular : plural}`;
}

function profileLabel(value) {
  const labels = {
    fast: "rapide",
    full: "complet",
    stealth: "discret",
  };
  return Object.prototype.hasOwnProperty.call(labels, value)
    ? labels[value]
    : text(value);
}

function severityLabel(value) {
  const labels = {
    informational: "Information",
    low: "Faible",
    medium: "Moyenne",
    high: "Élevée",
    critical: "Critique",
    unknown: "Inconnue",
  };
  return Object.prototype.hasOwnProperty.call(labels, value)
    ? labels[value]
    : text(value, "Inconnue");
}

function statusPresentation(value) {
  const normalized = typeof value === "string" ? value.toLowerCase() : "unknown";
  const known = {
    success: { label: "Réussi", tone: "success" },
    partial: { label: "Partiel", tone: "warning" },
    failed: { label: "Échec", tone: "danger" },
    skipped: { label: "Ignoré", tone: "neutral" },
    interrupted: { label: "Interrompu", tone: "danger" },
    empty: { label: "Aucun contrôle enregistré", tone: "neutral" },
    observed: { label: "Observé", tone: "info" },
    potential: { label: "À confirmer", tone: "warning" },
    confirmed: { label: "Confirmé", tone: "danger" },
  };
  return Object.prototype.hasOwnProperty.call(known, normalized)
    ? known[normalized]
    : { label: text(value, "Inconnu"), tone: "neutral" };
}

const dateFormat = new Intl.DateTimeFormat("fr-FR", {dateStyle:"medium", timeStyle:"short"});
function formatTimestamp(value) {
  if (typeof value !== "string" || !value) {
    return "Date indisponible";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return dateFormat.format(parsed);
}

function safeLocalReportUrl(value) {
  if (typeof value !== "string" || !value) {
    return "";
  }
  try {
    const base = "http://audit-suite.local";
    const parsed = new URL(value, base);
    const runId = parsed.searchParams.get("run_id") || "";
    const kind = parsed.searchParams.get("kind") || "";
    if (
      !value.startsWith("/api/report?") ||
      parsed.origin !== base ||
      [...parsed.searchParams].length !== 2 ||
      parsed.pathname !== "/api/report" ||
      parsed.hash ||
      !runIdPattern.test(runId) ||
      !reportKinds.has(kind)
    ) {
      return "";
    }
    return `${parsed.pathname}?${new URLSearchParams({ run_id: runId, kind })}`;
  } catch (_error) {
    return "";
  }
}

function sensitivePreviewItems(review) {
  const payload = asObject(review);
  const groups = [
    ["Cibles", payload.targets],
    ["Adresses d’actifs", payload.asset_addresses],
    ["Noms d’hôtes", payload.hostnames],
    ["Chemins de preuve", payload.evidence_paths],
  ];
  return groups.map(([label, source]) => {
    const group = asObject(source);
    return {
      label,
      count: numberOf(group.count),
      values: arrayOf(group.values).map((value) => text(value)),
      truncated: group.truncated === true,
    };
  });
}

function appendStatusBadge(parent, status) {
  const presentation = statusPresentation(status);
  return appendTextElement(parent, "span", presentation.label, {
    className: `status-badge status-${presentation.tone}`,
  });
}

function appendMetric(parent, label, value) {
  const item = document.createElement("div");
  item.className = "metric";
  appendTextElement(item, "dt", label, { className: "metric-label" });
  appendTextElement(item, "dd", value, { className: "metric-value" });
  parent.appendChild(item);
  return item;
}

function renderNotice(message, tone = "info") {
  const notice = clearElement(document.getElementById("results-alert"));
  notice.className = `notice notice-${tone}`;
  appendTextElement(notice, "p", message);
}

function hideNotice() {
  const notice = clearElement(document.getElementById("results-alert"));
  notice.className = "notice is-hidden";
}

const el = (id) => document.getElementById(id);
const add = (parent, tag, content, className) =>
  appendTextElement(parent, tag, content, {className});
function block(parent, tag, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  return parent.appendChild(node);
}
function details(parent, label) {
  const box = block(parent, "details");
  add(box, "summary", label);
  return box;
}

const pending = new Map();
async function request(channel, path, success, failure) {
  pending.get(channel)?.abort();
  const controller = new AbortController();
  pending.set(channel, controller);
  const timeout = setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch(path, {cache: "no-store", signal: controller.signal});
    const payload = await response.json();
    if (pending.get(channel) !== controller) return;
    if (!response.ok) failure(payload);
    else success(payload);
  } catch {
    if (pending.get(channel) === controller) failure({});
  } finally {
    clearTimeout(timeout);
    if (pending.get(channel) === controller) pending.delete(channel);
  }
}
function cancel(channel) {
  pending.get(channel)?.abort();
  pending.delete(channel);
}
function announce(message) {
  if (el("status")) el("status").textContent = message;
}
function selectableModules(payload) {
  return arrayOf(payload?.modules).filter((m) =>
    m?.selectable === true && typeof m.name === "string" && m.name.trim());
}
const names = new Map();
function moduleName(value) {
  const name = text(value).replace(/^modules\//, "");
  return names.get(name) || names.get(name + ".sh") || name;
}
function renderRoutes(data) {
  const table = clearElement(el("routes-table"));
  for (const route of arrayOf(data.routes)) {
    appendTableRow(table, [route.path, route.method, arrayOf(route.query).join(", ") || "Aucun"]);
  }
}
function renderStatus(snapshot, modules) {
  const s = snapshot.status;
  const known = s?.available === true;
  const required = arrayOf(s?.dependencies?.required);
  const missing = required.filter(d => d.available !== true).map(d => d.name);
  const platform = s?.capabilities?.platform?.supported;
  const base = known && platform === true && required.length > 0 &&
    !missing.length && s.ready === true;
  const title = !known ? "Diagnostic indisponible" : base ? "Socle présent" : "Socle à vérifier";
  const hint = !known ? "Actualisez pour réessayer la lecture." :
    platform !== true ? "Plateforme Linux à vérifier." :
    missing.length ? "Commandes à vérifier · " + missing.join(", ") :
    base ? "Les commandes de base sont présentes. Les outils dépendent des contrôles choisis." :
    "Vérifiez les commandes de base et le dossier des modules.";
  const deps = new Map(arrayOf(s?.dependencies?.optional).map(d => [d.name, d.available]));
  const knownCatalog = snapshot.modules?.available === true;
  const summary = knownCatalog ? countLabel(modules.length, "contrôle proposé", "contrôles proposés") : "Catalogue indisponible";
  const host = clearElement(el("diagnostic"));
  function panel(label, description) {
    const card = block(host, "article", "card");
    add(card, "h2", label);
    add(card, "p", description);
    return card;
  }
  panel(title, hint);
  const tools = panel(summary, "Vérification de la présence des outils par contrôle.");
  let complete = 0;
  for (const item of modules) {
    const commands = arrayOf(item.requirements?.commands);
    const absent = commands.filter(cmd => deps.get(cmd) !== true);
    const unknown = !known || absent.some(cmd => !deps.has(cmd));
    const label = unknown ? "présence inconnue" : absent.length ?
      "à installer ou vérifier · " + absent.join(", ") : "outils présents";
    if (!unknown && !absent.length) complete++;
    add(tools, "p", item.display_name + " — " + label);
  }
  const access = s?.capabilities?.privileges?.raw_socket_available;
  panel("Droits et limites", !known || typeof access !== "boolean" ?
    "Droits système inconnus." : access ?
    "Accès réseau spécialisé détecté. Vérifiez le périmètre autorisé avant toute exécution." :
    "Accès réseau spécialisé absent. Certains contrôles seront limités ou ignorés.");
  el("base-summary").textContent = title;
  el("base-hint").textContent = hint;
  el("catalog-summary").textContent = summary;
  el("selection").dataset.tools = known && modules.length ?
    `Outils présents pour ${complete} sur ${modules.length}.` : "Disponibilité des outils inconnue.";
}
const selectedInputs = () => [...document.querySelectorAll('input[name="plan-module"]:checked')];
const allSelected = () => el("plan-categories-mode").value === "all";
function refreshSelection() {
  const container = el("plan-module-selector");
  container.disabled = allSelected();
  container.hidden = allSelected();
  const total = el("module-options").childElementCount;
  const count = allSelected() ? total : selectedInputs().length;
  el("selection").textContent = total ?
    `${count} sur ${total} inclus. ${el("selection").dataset.tools}` :
    "Aucun contrôle proposé. Vérifiez l’installation et actualisez.";
  el("preview").disabled = !total;
}
const selection = new Set();
function renderModuleSelector(modules) {
  const options = clearElement(el("module-options"));
  names.clear();
  for (const item of modules) {
    names.set(item.name, item.display_name);
    const label = block(options, "label", "option");
    const checkbox = block(label, "input");
    checkbox.type = "checkbox";
    checkbox.name = "plan-module";
    checkbox.value = item.name;
    checkbox.checked = selection.has(item.name);
    const description = block(label, "span");
    add(description, "strong", item.display_name);
    add(description, "small", text(item.limitations, "Vérification expérimentale."));
  }
  refreshSelection();
}

const fields = {
  targets: "plan-targets", name: "plan-name", modules: "plan-categories-mode",
};
function resetPlan() {
  cancel("plan");
  for (const [field,id] of Object.entries(fields)) {
    el(id).removeAttribute("aria-invalid");
    el(field + "-error").textContent = "";
  }
  el("plan-data").hidden = true;
  el("plan-data").open = false;
  el("plan-json").textContent = "";
  clearElement(el("plan-summary"));
  el("plan-heading").textContent = "À relire avant de continuer";
  el("plan-hint").textContent = "Vérifiez les cibles et les contrôles. Affichez un nouvel aperçu après chaque modification.";
  refreshSelection();
}
function invalid(field, message) {
  const control = el(fields[field]);
  el(field + "-error").textContent = message;
  control.setAttribute("aria-invalid", "true");
  control.focus();
  announce(message);
}
function loadPlan(event) {
  event.preventDefault();
  resetPlan();
  const name = el("plan-name").value.trim();
  const raw = el("plan-targets").value.trim();
  if (!raw || /(^,|,\s*,|,$)/.test(raw)) return invalid("targets", "Renseignez chaque cible et retirez les virgules en trop.");
  if (name && !runIdPattern.test(name)) return invalid("name", "Corrigez le nom ou laissez ce champ vide.");
  const targets = raw.split(/[,\s]+/);
  if (targets.some(t => !/^(?:\d{1,3}\.){3}\d{1,3}(?:\/(?:[0-9]|[12][0-9]|3[0-2]))?$/.test(t) ||
      t.split("/")[0].split(".").some(part => Number(part) > 255 || /^0\d/.test(part)))) {
    return invalid("targets", "Utilisez une adresse IPv4 valide par cible, éventuellement suivie d’un préfixe de 0 à 32.");
  }
  const checked = selectedInputs().map(input => input.value);
  const total = el("module-options").childElementCount;
  if (!total || (!allSelected() && !checked.length)) {
    return invalid("modules", "Cochez au moins un contrôle ou choisissez explicitement tous les contrôles.");
  }
  const params = new URLSearchParams({
    targets: targets.join(","), profile: el("plan-profile").value,
    categories: allSelected() ? "all" : checked.join(","),
  });
  if (name) params.set("run_id", name);
  announce("Préparation de l’aperçu…");
  request("plan", "/api/plan?" + params, (plan) => {
    const planned = arrayOf(plan.selected_modules).map(m => String(m).replace(/^modules\//, ""));
    const expected = allSelected() ? [...names.keys()] : checked;
    if (planned.length !== expected.length || !expected.every(m => planned.includes(m)) ||
        JSON.stringify(plan.targets) !== JSON.stringify(targets)) {
      return invalid("modules", "Le périmètre reçu diffère de la demande. Actualisez le catalogue et vérifiez les cibles.");
    }
    const host = el("plan-summary");
    el("plan-heading").textContent = `${countLabel(targets.length, "cible")} · ${countLabel(planned.length, "contrôle")}`;
    el("plan-hint").textContent = "Simulation uniquement. Comparez ce périmètre à l’autorisation. Le terminal demandera une confirmation séparée.";
    add(host, "p", `${text(plan.run_id)} · Profil ${profileLabel(plan.profile)}`);
    add(host, "h3", "Cibles retenues");
    add(host, "p", plan.targets.join(", "));
    add(host, "h3", "Contrôles prévus");
    const list = block(host, "ul");
    for (const m of planned) add(list, "li", moduleName(m));
    el("plan-json").textContent = JSON.stringify(plan, null, 2);
    el("plan-data").hidden = false;
    el("plan-heading").focus();
    announce("Aperçu disponible. Aucun contrôle lancé.");
  }, (error) => {
    if (error.param === "run_id") return invalid("name", "Choisissez un nom valide ou laissez le champ vide.");
    if (error.param === "categories") return invalid("modules", "Actualisez le catalogue et vérifiez votre sélection.");
    if (error.param === "targets") return invalid("targets", "Vérifiez les adresses privées et la taille des réseaux saisis.");
    const msg = error.error === "command_failed" ?
      "Aperçu refusé. Vérifiez les adresses privées, les contrôles et la disponibilité du nom choisi." :
      "Aperçu indisponible. Vérifiez l’installation locale puis réessayez. Les choix sont conservés.";
    el("plan-heading").textContent = "Aperçu indisponible";
    el("plan-hint").textContent = msg;
    el("plan-heading").focus();
    announce(msg);
  });
}

const priorities = new Map([
  ["immediate","Immédiate"], ["short_term","À court terme"],
  ["planned","À planifier"], ["monitor","À surveiller"],
]);
function isAction(f) {
  return ["observed","potential","confirmed"].includes(f.validation_status)
    && f.severity !== "informational" && priorities.has(f.remediation?.priority);
}
function renderFindings(parent, items) {
  const actions = items.filter(isAction);
  const order = [...priorities.keys()];
  actions.sort((a,b) => order.indexOf(a.remediation.priority) - order.indexOf(b.remediation.priority));
  add(parent, "h3", actions.length ? countLabel(actions.length, "action prioritaire", "actions prioritaires") :
    "Aucune action prioritaire identifiée");
  const others = items.filter(item => !isAction(item));
  function renderFinding(f, host) {
    const card = block(host, "section", "finding");
    const fix = asObject(f.remediation);
    const score = asObject(f.scoring);
    const top = block(card, "div", "bar");
    appendStatusBadge(top, f.validation_status);
    add(top, "span", isAction(f) ? priorities.get(fix.priority) : "Hors priorités", "muted");
    add(card, "h4", text(f.title, "Constat sans titre"));
    const asset = [f.asset?.hostname, f.asset?.address].filter(Boolean).join(" · ");
    add(card, "p", asset || text(f.asset?.id, "Actif non renseigné"), "muted");
    add(card, "p", text(f.observation, "Observation non renseignée"));
    if (f.validation_status === "potential") {
      add(card, "p", "Confirmez cette observation avant toute modification.", "notice notice-warning");
    }
    if (fix.action) add(card, "p", fix.action, "action");
    const info = details(card, "Preuves, justification et vérification");
    const fields = block(info, "dl", "description");
    const confidence = new Map([["low","Faible"],["medium","Moyenne"],["high","Élevée"]]);
    appendMetric(fields, "Gravité", severityLabel(f.severity));
    appendMetric(fields, "Confiance", confidence.get(f.confidence) || "Non précisée");
    const rated = score.status === "scored" && Number.isFinite(score.score);
    appendMetric(fields, "Évaluation", rated ?
      `${score.score.toLocaleString("fr-FR")} sur ${text(score.scale)} · ${text(score.method, "Méthode non précisée")}` :
      "Sans note");
    appendMetric(fields, "Justification", text(score.rationale, "Raison non documentée"));
    appendMetric(fields, "Origine", text(f.source?.provenance, "Non précisée"));
    appendMetric(fields, "Impact", text(f.impact, "Non précisé"));
    if (fix.rationale) appendMetric(fields, "Pourquoi intervenir", fix.rationale);
    appendMetric(fields, "Vérification", text(fix.verification, "À définir avec le responsable"));
    appendMetric(fields, "Limites", arrayOf(f.limitations).join(" ") || "Non documentées");
    appendMetric(fields, "Pièces justificatives", arrayOf(f.evidence).map(e => e?.path).filter(Boolean).join(" · ") || "Aucune pièce référencée");
  }
  for (const f of actions) renderFinding(f, parent);
  if (others.length) {
    const box = details(parent, countLabel(others.length, "autre constat", "autres constats"));
    for (const f of others) renderFinding(f, box);
  }
}
function renderExportReview(parent, payload) {
  add(parent, "h3", "Rapports et confidentialité");
  add(parent, "p", "Les rapports privés et techniques contiennent des données sensibles. La copie filtrée reste à relire intégralement avant tout partage. Aucun fichier n’est envoyé.");
  const reports = arrayOf(payload.reports);
  const names = new Map([["private","Rapport privé"],["technical","Rapport technique"],["shareable","Copie filtrée"]]);
  const review = payload.export_review;
  const canReview = review && ["targets","asset_addresses","hostnames","evidence_paths"].every(key =>
    Array.isArray(review[key]?.values) && Number.isInteger(review[key]?.count));
  let check;
  if (!reports.some(r => r?.available === true)) {
    add(parent, "p", "Aucun rapport disponible. Consultez le bilan des exports dans le terminal.");
    return;
  }
  if (canReview) {
    const preview = details(parent, "Prévisualiser les données sensibles");
    preview.className = "sensitive-preview";
    add(preview, "p", "Cet inventaire du dossier privé peut être incomplet. Vérifiez aussi l’impression, les textes et les pièces de la copie.");
    for (const group of sensitivePreviewItems(review)) {
      add(preview, "strong", `${group.label} (${group.count})`);
      add(preview, "p", (group.values.join(", ") || "Aucune valeur listée") + (group.truncated ? " · Liste abrégée" : ""));
    }
    const label = block(preview, "label", "option");
    check = block(label, "input");
    check.type = "checkbox";
    check.id = "export-review-confirm";
    add(label, "span", "J’ai examiné cet inventaire. Je vais relire la copie filtrée avant tout envoi.");
  } else add(parent, "p", "Inventaire indisponible. Ouverture des rapports suspendue.");
  for (const [kind,label] of names) {
    const report = reports.find(item => item?.kind === kind);
    const url = report?.available === true && safeLocalReportUrl(report.url);
    const expected = "/api/report?" + new URLSearchParams({run_id:payload.run.run_id, kind});
    if (!url || url !== expected) {
      add(parent, "p", label + " · Indisponible pour cet audit", "muted");
      continue;
    }
    const link = add(parent, "a", label + " ↗ (nouvel onglet)", "report-link");
    function toggle() {
      if (!check?.checked) {
        link.removeAttribute("href");
        link.className = "report-link is-disabled";
        link.setAttribute("aria-disabled", "true");
      } else {
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.className = "report-link";
        link.removeAttribute("aria-disabled");
      }
    }
    toggle();
    check?.addEventListener("change", toggle);
    if (kind === "shareable") {
      if (check) add(parent, "small", "Ouvrez l’inventaire et confirmez sa lecture pour activer la copie.");
    }
  }
}

function renderRunDetail(payload, host = el("run-detail"), demo = false) {
  clearElement(host);
  if (!payload?.found || !payload.run) {
    add(host, "h2", "Audit introuvable");
    add(host, "p", "Rechargez la liste pour retrouver les bilans disponibles.");
    return;
  }
  const run = payload.run;
  const summary = run.summary || run;
  const heading = block(host, "div", "bar");
  add(heading, "h2", run.run_id);
  appendStatusBadge(heading, summary.status);
  if (!demo) add(host, "p", `${formatTimestamp(run.created_at)} · Profil ${profileLabel(run.profile)}`, "muted");
  const full = payload.detail_source === "manifest";
  const findings = arrayOf(run.findings).filter(f => f && typeof f === "object");
  const n = summary.findings?.total_count ?? run.finding_count ?? (Array.isArray(run.findings) ? findings.length : null);
  const count = Number.isInteger(n) ? countLabel(n,"constat enregistré","constats enregistrés") : "Nombre de constats inconnu";
  const modules = arrayOf(run.modules);
  const total = Math.max(numberOf(summary.module_count), modules.length, arrayOf(run.selected_modules).length);
  const tally = (status) => full ? modules.filter(m => m?.status === status).length : summary[status + "_count"];
  const success = tally("success");
  const metrics = block(host, "dl", "metrics");
  appendMetric(metrics, "Terminés", Number.isInteger(success) && total ? `${success} sur ${total}` : "Non établi");
  appendMetric(metrics, "Partiels", tally("partial") ?? "Inconnu");
  appendMetric(metrics, "Ignorés", tally("skipped") ?? "Inconnu");
  appendMetric(metrics, "Échecs", tally("failed") ?? "Inconnu");
  if (!full) {
    const missing = ["manifest_missing","manifest_unavailable","manifest_path_missing"].includes(payload.detail_error);
    add(host, "p", count + ". Détail indisponible. " + (missing ? "Fiche absente ou inaccessible." :
      "Fiche illisible ou incohérente.") + " Seul le résumé de l’historique est disponible.", "notice notice-warning");
    return;
  }
  if (!modules.length || success !== total || summary.status !== "success") {
    const coverage = modules.length ? "Couverture incomplète." : "Aucun contrôle enregistré.";
    add(host, "p", coverage + " Ce bilan ne permet pas de conclure sur tout le périmètre.", "notice notice-warning");
  }
  const checks = details(host, "Périmètre et état des vérifications");
  add(checks, "p", arrayOf(run.targets).join(", ") || "Périmètre non renseigné");
  for (const m of modules) {
    const line = block(checks, "div", "bar");
    add(line, "strong", moduleName(m?.name || m?.module || m?.id));
    appendStatusBadge(line, m?.status);
    if (m?.reason) {
      const guidance = m.reason === "interrupted" ? "Contrôle interrompu." :
        m.reason === "cancelled before start" ? "Annulé avant le démarrage." :
        m.status === "skipped" ? "Vérifiez les outils et droits requis avant un nouvel essai." :
        "Consultez le journal local pour comprendre la limite signalée.";
      add(checks, "p", demo ? m.reason : guidance);
      if (!demo) add(details(checks, "Motif technique"), "p", m.reason);
    }
  }
  if (!Array.isArray(run.findings) || n !== findings.length || run.findings.length !== findings.length) {
    add(host, "p", count + ". Détail des constats incomplet. Vérifiez le dossier privé.", "notice notice-warning");
  } else if (n === 0) {
    add(host, "p", "Aucun constat enregistré dans cette fiche.");
  } else {
    add(host, "p", count, "muted");
    renderFindings(host, findings);
  }
  if (!demo) renderExportReview(host, payload);
}
function example() {
  renderRunDetail({found:true, detail_source:"manifest", run:{
    run_id:"Atelier fictif", targets:["Poste de démonstration"],
    summary:{status:"partial"}, modules:[
      {name:"Inventaire",status:"success"},
      {name:"Vérification de la sauvegarde",status:"skipped",reason:"Pièce justificative manquante."},
    ], findings:[{
      title:"Sauvegarde à vérifier", severity:"medium", validation_status:"potential",
      asset:{hostname:"Poste de démonstration"}, confidence:"medium",
      observation:"L’inventaire ne précise pas la date de la dernière copie.",
      impact:"Une restauration récente pourrait être impossible.",
      source:{provenance:"Inventaire fictif fourni pour cette démonstration."},
      scoring:{rationale:"La date seule ne suffit pas à mesurer le risque."},
      evidence:[{path:"Extrait fictif de l’inventaire · ligne 3"}],
      limitations:["Le contenu des sauvegardes n’a pas été vérifié."],
      remediation:{priority:"short_term", action:"Demandez au responsable la date du dernier essai de restauration.",
        verification:"Consignez le résultat de l’essai dans l’inventaire."},
    }],
  }}, el("example-run"), true);
}

let current = "";
let opened = "";
let cursor = null;
const buttons = new Map();
let invalidIds = 0;
let readErrors = 0;
function selectRun(id) {
  buttons.get(current)?.removeAttribute("aria-current");
  current = id;
  buttons.get(id)?.setAttribute("aria-current", "true");
}
function loadRunDetail(id) {
  selectRun(id);
  opened = id;
  const host = clearElement(el("run-detail"));
  add(host, "p", "Ouverture du bilan…");
  request("detail", "/api/run?" + new URLSearchParams({run_id:id}), result => {
    if (result.run?.run_id !== id) {
      renderRunDetail(null);
      announce("Fiche absente ou incohérente.");
      return;
    }
    renderRunDetail(result);
    announce("Bilan affiché · " + id);
  }, () => {
    renderMessageBlock(host, "Fiche indisponible. Sélectionnez à nouveau ce bilan pour réessayer.");
    announce("Impossible de lire la fiche.");
  });
}
function renderHistoryList(history, latest, append = false) {
  const host = el("history-list");
  if (!append || !buttons.size) {
    clearElement(host);
    buttons.clear();
    current = "";
  }
  for (const run of arrayOf(history?.runs)) {
    const id = run?.run_id;
    if (typeof id !== "string" || !runIdPattern.test(id) || buttons.has(id)) continue;
    const button = block(host, "button", "history-item");
    button.type = "button";
    add(button, "strong", id);
    add(button, "span", formatTimestamp(run.created_at), "muted");
    const line = block(button, "span", "bar");
    appendStatusBadge(line, run.status);
    add(line, "span", Number.isInteger(run.finding_count) ? countLabel(run.finding_count, "constat") : "Nombre inconnu");
    button.addEventListener("click", () => loadRunDetail(id));
    buttons.set(id, button);
  }
  if (!buttons.size) {
    const empty = history?.available !== false && !history?.degraded && !history?.has_more;
    if (!append) add(host, "p", empty ? "Aucun audit enregistré pour le moment." : "Aucune fiche lisible sur cette page.");
    const detail = clearElement(el("run-detail"));
    add(detail, "h2", empty ? "Historique vide" : "Détail indisponible");
    const link = add(detail, "a", "Voir un exemple");
    link.href = "#exemple";
    return "";
  }
  if (!current) selectRun(buttons.has(latest?.run_id) ? latest.run_id : buttons.keys().next().value);
  return current;
}
function renderResults(snapshot, append = false) {
  const h = snapshot.history || {available:false};
  if (!append) {
    opened = "";
    cancel("detail");
    cancel("page");
    readErrors = invalidIds = 0;
  }
  const rejected = numberOf(h.degradation?.invalid_run_id_count);
  invalidIds += rejected;
  readErrors += Math.max(0, numberOf(h.error_count ?? (h.degraded ? snapshot.error_count : 0)) - rejected);
  if (h.available === false) renderNotice("Historique indisponible. Réessayez après avoir vérifié l’accès au dossier.", "warning");
  else if (readErrors || invalidIds) {
    renderNotice(`Lecture partielle · ${readErrors} entrée(s) illisible(s) · ${invalidIds} identifiant(s) invalide(s) exclu(s).`, "warning");
  } else hideNotice();
  cursor = h.has_more ? h.next_cursor : null;
  if (el("more")) {
    el("more").hidden = !cursor;
    el("more").disabled = false;
  }
  const first = !current || !append;
  const id = renderHistoryList(h, snapshot.latest?.latest, append);
  if (id && first && !el("resultats")?.hidden) loadRunDetail(id);
  if (el("history-summary")) {
    el("history-summary").textContent = h.available === false ? "Historique indisponible" :
      !buttons.size && !cursor && !h.degraded ? "Aucun bilan enregistré" :
      countLabel(buttons.size, "bilan affiché", "bilans affichés") + (cursor ? " · Voir plus" : "");
  }
}
function moreHistory() {
  if (!cursor) return;
  const before = buttons.size;
  el("more").disabled = true;
  request("page", "/api/history?" + new URLSearchParams({limit:50, cursor}), history => {
    renderResults({history}, true);
    const next = Array.from(buttons.values())[before];
    (next || (cursor ? el("more") : el("results-retry"))).focus();
    announce(`${buttons.size - before} bilans supplémentaires affichés.`);
  }, () => {
    el("more").disabled = false;
    renderNotice("Page indisponible. Rechargez la liste pour reprendre au début.", "warning");
    announce("Impossible de lire cette page.");
  });
}
function render(snapshot) {
  const modules = snapshot.modules?.available === true ? selectableModules(snapshot.modules) : [];
  renderStatus(snapshot, modules);
  renderModuleSelector(modules);
  resetPlan();
  renderResults(snapshot);
  const fresh = buttons.size > 0;
  el("welcome-label").textContent = fresh ? "Dernier bilan disponible" : "Prise en main";
  el("welcome-title").textContent = fresh ? current : "Découvrir un bilan d’audit";
  el("welcome-hint").textContent = fresh ?
    "Vérifiez la couverture des contrôles et les preuves avant de décider des prochaines actions." :
    "Ouvrez un exemple fictif pour comprendre les priorités, les preuves et les limites. Aucune adresse à saisir.";
  el("last").hidden = !fresh;
  el("sample").className = fresh ? "secondary" : "button";
  announce(snapshot.state === "ready" ? "Données locales actualisées." :
    "Données partielles ou installation à vérifier. L’exemple reste disponible.");
}
function refreshDashboard() {
  announce("Actualisation en cours…");
  request("dashboard", "/api/snapshot", render, () => {
    render({});
    announce("Service local indisponible. Vérifiez le serveur puis actualisez. L’exemple reste disponible.");
  });
}
function navigate(focus) {
  const pages = Array.from(document.querySelectorAll(".page"));
  const active = pages.find(p => "#" + p.id === location.hash) || pages[0];
  for (const page of pages) page.hidden = page !== active;
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + active.id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (active.id === "resultats" && current && current !== opened) loadRunDetail(current);
  if (focus) {
    active.querySelector("h1").focus({preventScroll:true});
    window.scrollTo(0,0);
  }
}
function startDashboard() {
  example();
  navigate(false);
  window.addEventListener("hashchange", () => navigate(true));
  el("last").addEventListener("click", () => {
    const latest = buttons.keys().next().value;
    if (latest && latest !== current) selectRun(latest);
  });
  el("refresh").addEventListener("click", refreshDashboard);
  el("results-retry").addEventListener("click", refreshDashboard);
  el("more").addEventListener("click", moreHistory);
  el("plan").addEventListener("submit", loadPlan);
  el("plan").addEventListener("input", event => {
    if (event.target.name === "plan-module") {
      if (event.target.checked) selection.add(event.target.value);
      else selection.delete(event.target.value);
    }
    resetPlan();
  });
  el("api").addEventListener("toggle", () => {
    if (el("api").open) request("routes", "/api/routes", renderRoutes,
      () => renderMessageRow(el("routes-table"), "Liste indisponible. Rouvrez ce panneau pour réessayer."));
  });
  refreshDashboard();
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { appendTextElement, appendTableRow, renderMessageRow, selectableModules,
    safeLocalReportUrl, statusPresentation, sensitivePreviewItems, renderHistoryList,
    renderResults, renderRunDetail, isAction };
} else startDashboard();
