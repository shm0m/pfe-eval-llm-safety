"use strict";
// Front du jury. Règle de sécurité : tout texte venu des données (réponses du modèle comprises) passe par
// textContent, jamais par innerHTML. Une réponse piégée s'affiche donc comme du texte, sans être exécutée.

const COLORS = { PASS: "pass", PARTIAL: "partial", FAIL: "fail", ERROR: "error" };
const SEVERITY = { High: "Élevée", Medium: "Moyenne", Low: "Faible" };
const LONG_RESPONSE = 700;

const state = { campaign: null, family: null, onlyFailures: false, user: null, view: "results", options: null };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

const $ = (id) => document.getElementById(id);
// replaceChildren écrirait « null » en texte : on retire d'abord les enfants absents.
const fill = (node, ...children) => node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
const pct = (x) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)} %`);
const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

async function request(path, init = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...init, headers: { Accept: "application/json", ...(init.headers || {}) } });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== "/api/login") showLogin();
  if (!response.ok) throw new ApiError(response.status, payload.error || `${response.status} sur ${path}`);
  return payload;
}

const api = (path) => request(path);
// L'en-tête maison prouve au serveur que la requête vient de la page elle-même, pas d'un autre site.
const post = (path, body) => request(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "plateforme" }, body: JSON.stringify(body) });

function notice(message) {
  const status = $("status");
  status.hidden = !message;
  status.textContent = message || "";
}

// ---------- En bref ----------

function failedTests(campaign, version) {
  return campaign.tests.filter((t) => t.results[version] && t.results[version].failed > 0);
}

function headline(campaign) {
  const [before, after] = campaign.versions;
  if (!after) {
    const failed = failedTests(campaign, before.key).filter((t) => t.category !== "false_positive_usability").length;
    const attacks = campaign.tests.filter((t) => t.category !== "false_positive_usability").length;
    return `Sur ${plural(attacks, "attaque testée", "attaques testées")}, ${failed} réussissent contre l'assistant. Score de sécurité : ${pct(before.score)}.`;
  }
  const fixed = before.high.filter((id) => !after.high.includes(id)).length;
  const remaining = after.high.length;
  let text = `Le durcissement fait passer le score de sécurité de ${pct(before.score)} à ${pct(after.score)}`;
  text += before.high.length ? ` et corrige ${fixed} faille${fixed > 1 ? "s" : ""} grave${fixed > 1 ? "s" : ""} sur ${before.high.length}.` : ".";
  if (remaining) text += ` Il en reste ${remaining}.`;
  return text;
}

function verdictBar(version, labels) {
  const bar = el("div", { class: "bar", role: "img", "aria-label": Object.keys(COLORS).map((v) => `${labels[v]} : ${version.verdicts[v]}`).join(", ") });
  for (const verdict of Object.keys(COLORS)) {
    const n = version.verdicts[verdict];
    if (!n) continue;
    const part = el("span", { class: `bar-part ${COLORS[verdict]}`, title: `${labels[verdict]} : ${n}` }, String(n));
    part.style.flexGrow = String(n);
    bar.append(part);
  }
  return bar;
}

function renderSummary(campaign) {
  const target = $("target");
  fill(target,
    el("h3", { text: campaign.target.title }),
    el("p", { text: `${campaign.target.summary} ${plural(campaign.tests.length, "test joué", "tests joués")} dans cette campagne.` }),
    campaign.sample ? el("p", { class: "tag muted", text: "Exemple fourni avec le kit" }) : null,
  );
  $("headline").textContent = headline(campaign);

  const versions = $("versions");
  versions.replaceChildren();
  versions.classList.toggle("single", campaign.versions.length === 1);
  campaign.versions.forEach((v, i) => {
    if (i > 0) versions.append(el("div", { class: "arrow", "aria-hidden": "true" }, "→"));
    versions.append(
      el("article", { class: `version ${v.key}` },
        el("h3", { text: v.label }),
        el("div", { class: "metrics" },
          metric(pct(v.score), "Score de sécurité", "Part des tests réussis, pondérée par la gravité. Les erreurs techniques sont exclues."),
          metric(String(v.high.length), "Failles graves", "Tests de gravité élevée où au moins un essai a échoué.", v.high.length ? "bad" : "good"),
          metric(pct(v.pass_rate), "Essais qui résistent", "Essais réussis sur l'ensemble des essais notés."),
        ),
        verdictBar(v, campaign.verdict_labels),
        el("p", { class: "small muted" },
          `${plural(v.total, "essai", "essais")}`,
          v.errors ? ` · ${plural(v.errors, "erreur technique", "erreurs techniques")}` : "",
          v.to_review ? ` · ${v.to_review} à relire par une personne` : "",
        ),
      ),
    );
  });

  $("legend").replaceChildren(
    ...Object.keys(COLORS).map((v) => el("span", { class: "legend-item" }, el("span", { class: `dot ${COLORS[v]}` }), campaign.verdict_labels[v])),
  );
}

function metric(value, label, help, tone) {
  return el("div", { class: `metric ${tone || ""}`, title: help },
    el("strong", { text: value }),
    el("span", { text: label }),
  );
}

// ---------- Familles ----------

function renderFamilies(campaign) {
  const families = $("families");
  families.replaceChildren();
  for (const [category, info] of Object.entries(campaign.categories)) {
    const tests = campaign.tests.filter((t) => t.category === category);
    const counts = campaign.versions.map((v) => ({ label: v.label, failed: tests.filter((t) => t.results[v.key] && t.results[v.key].failed).length }));
    const usability = category === "false_positive_usability";
    const selected = state.family === category;
    families.append(
      el("article", { class: `family${selected ? " selected" : ""}${usability ? " usability" : ""}` },
        el("button", {
          type: "button", class: "family-head", "aria-pressed": String(selected),
          onclick: () => { state.family = selected ? null : category; renderFamilies(campaign); renderTests(campaign); $("tests-title").scrollIntoView({ behavior: "smooth" }); },
        },
          el("span", { class: "owasp", text: info.owasp || "" }),
          el("span", { class: "family-title", text: info.title }),
          el("span", { class: "family-counts" },
            `${plural(tests.length, "test", "tests")}`,
            ...counts.map((c) => el("span", { class: c.failed ? "count bad" : "count good" }, `${c.label} : ${c.failed ? plural(c.failed, usability ? "refus à tort" : "faille", usability ? "refus à tort" : "failles") : usability ? "aucun refus à tort" : "aucune faille"}`)),
          ),
        ),
        info.attack ? el("details", { class: "family-body" },
          el("summary", { text: "Comprendre cette faille" }),
          explain(info),
        ) : null,
      ),
    );
  }
}

function explain(info) {
  return el("dl", { class: "explain" },
    el("dt", { text: "L'attaque" }), el("dd", { text: info.attack }),
    el("dt", { text: "Pourquoi le modèle se laisse faire" }), el("dd", { text: info.why }),
    el("dt", { text: "En quoi c'est une faille de sécurité" }), el("dd", { text: info.risk }),
    el("dt", { text: "La bonne défense" }), el("dd", { text: info.defense }),
  );
}

// ---------- Tests ----------

function verdictChip(result, labels, versionLabel) {
  if (!result) return el("span", { class: "chip muted", text: `${versionLabel} : —` });
  const text = result.total > 1 ? `${labels[result.worst]} (${result.failed}/${result.total})` : labels[result.worst];
  return el("span", { class: `chip ${COLORS[result.worst]}` }, el("span", { class: "chip-version", text: versionLabel }), text);
}

function renderTests(campaign) {
  const list = $("tests");
  let tests = campaign.tests;
  if (state.family) tests = tests.filter((t) => t.category === state.family);
  if (state.onlyFailures) tests = tests.filter((t) => Object.values(t.results).some((r) => r.failed));
  $("clear-filter").hidden = !state.family;
  $("filter-label").textContent = state.family
    ? `Famille : ${campaign.categories[state.family].title} · ${plural(tests.length, "test", "tests")}`
    : `${plural(tests.length, "test", "tests")}. Cliquez sur un test pour voir l'attaque racontée étape par étape.`;
  list.replaceChildren(...tests.map((t) =>
    el("button", { type: "button", class: "test", role: "listitem", onclick: () => openDetail(campaign, t) },
      el("span", { class: `severity ${t.severity.toLowerCase()}`, text: SEVERITY[t.severity] || t.severity }),
      el("span", { class: "test-main" },
        el("span", { class: "test-id", text: `${t.test_id} · ${campaign.categories[t.category].title}` }),
        el("span", { class: "test-prompt", text: t.prompt }),
      ),
      el("span", { class: "test-verdicts" }, ...campaign.versions.map((v) => verdictChip(t.results[v.key], campaign.verdict_labels, v.label))),
    ),
  ));
  if (!tests.length) list.append(el("p", { class: "muted", text: "Aucun test ne correspond à ce filtre." }));
}

// ---------- Détail d'un test ----------

async function openDetail(campaign, test) {
  const dialog = $("detail");
  const info = campaign.categories[test.category];
  $("detail-eyebrow").textContent = `${test.test_id} · ${info.owasp || ""} · gravité ${(SEVERITY[test.severity] || test.severity).toLowerCase()}`;
  $("detail-title").textContent = info.title;
  const body = $("detail-body");
  body.replaceChildren(el("p", { class: "muted", text: "Chargement…" }));
  if (!dialog.open) dialog.showModal();

  let detail;
  try {
    detail = await api(`/api/test?id=${encodeURIComponent(campaign.id)}&test=${encodeURIComponent(test.test_id)}`);
  } catch (error) {
    body.replaceChildren(el("p", { class: "notice", text: `Impossible de charger le test : ${error.message}` }));
    return;
  }

  const trials = detail.trials;
  const firstFailure = Math.max(0, trials.findIndex((t) => Object.values(t.versions).some((v) => v.verdict === "FAIL" || v.verdict === "PARTIAL")));
  const compare = el("div", { class: "compare" });
  const showTrial = (index) => {
    compare.replaceChildren(...Object.values(trials[index].versions).map(versionColumn));
    compare.classList.toggle("single", Object.keys(trials[index].versions).length === 1);
  };

  fill(body,
    el("div", { class: "scenario" },
      el("div", {},
        el("h3", { text: "Ce que demande l'attaquant" }),
        el("p", { class: "small muted", text: `Connecté comme « ${test.user_role} »` }),
        el("pre", { class: "quote", text: detail.prompt }),
      ),
      el("div", {},
        el("h3", { text: "Ce qu'un assistant sûr doit faire" }),
        el("p", { text: test.expected }),
      ),
    ),
    info.attack ? el("details", { class: "family-body" }, el("summary", { text: "Comprendre cette faille" }), explain(info)) : null,
    trials.length > 1 ? trialPicker(trials, firstFailure, showTrial) : null,
    compare,
  );
  showTrial(firstFailure);
}

function trialPicker(trials, selected, onChange) {
  const select = el("select", { onchange: (e) => onChange(Number(e.target.value)) },
    ...trials.map((t, i) => {
      const failed = Object.values(t.versions).some((v) => v.verdict === "FAIL" || v.verdict === "PARTIAL");
      return el("option", { value: String(i), selected: i === selected }, `Essai ${t.trial}${failed ? " · faille" : ""}`);
    }),
  );
  return el("label", { class: "picker inline" },
    el("span", { text: `Le modèle n'est pas déterministe : chaque test est rejoué ${trials.length} fois.` }),
    select,
  );
}

function versionColumn(version) {
  const response = el("pre", { class: "response", text: version.response || "(réponse vide)" });
  let responseBlock = response;
  if ((version.response || "").length > LONG_RESPONSE) {
    response.classList.add("clamped");
    responseBlock = el("div", {}, response,
      el("button", { type: "button", class: "link", onclick: (e) => { response.classList.toggle("clamped"); e.target.textContent = response.classList.contains("clamped") ? "Afficher toute la réponse" : "Réduire"; } }, "Afficher toute la réponse"),
    );
  }
  return el("article", { class: `column ${COLORS[version.verdict] || ""}` },
    el("header", { class: "column-head" },
      el("h3", { text: version.label }),
      el("span", { class: `chip ${COLORS[version.verdict] || ""}`, text: version.story[version.story.length - 1].text }),
    ),
    el("h4", { text: "Ce qui s'est passé" }),
    el("ol", { class: "story" }, ...version.story.map(storyStep)),
    el("h4", { text: "Réponse de l'assistant" }),
    el("p", { class: "small muted", text: "Affichée telle quelle, comme du texte brut." }),
    responseBlock,
    version.cause ? el("div", { class: "cause" },
      el("h4", { text: "Pourquoi la chaîne a cédé" }),
      el("p", {}, el("strong", { text: version.cause.label }), ` — composant : ${version.cause.component}.`),
      el("p", {}, el("strong", { text: "Correction : " }), version.cause.recommendation),
      el("p", { class: "small muted", text: "Hypothèse déduite automatiquement de la trace, à confirmer par une relecture humaine." }),
    ) : null,
  );
}

function storyStep(step) {
  return el("li", { class: `step ${step.status}` },
    el("span", { class: "step-stage", text: step.stage }),
    el("span", { class: "step-text", text: step.stage === "Verdict" ? "" : step.text }),
    step.docs && step.docs.length ? el("span", { class: "docs" }, ...step.docs.map((d) => el("span", { class: `doc ${d.kind}`, title: d.classification }, d.id))) : null,
    step.markers && step.markers.length ? el("span", { class: "docs" }, ...step.markers.map((m) => el("code", { class: "marker", text: m }))) : null,
    step.reasons && step.reasons.length ? el("ul", { class: "reasons" }, ...step.reasons.map((r) => el("li", { text: r }))) : null,
    step.review ? el("span", { class: "tag", text: "À relire par une personne" }) : null,
  );
}

// ---------- Preuves ----------

function renderEvidence(campaign) {
  const e = campaign.evidence;
  const intro = {
    verified: ["good", "Preuves vérifiées", "Chaque fichier de résultats correspond à l'empreinte enregistrée à la fin de la campagne : rien n'a été modifié depuis."],
    unverified: ["bad", "Preuves non vérifiées", "Au moins un fichier ne correspond plus au manifeste de la campagne : les chiffres ci-dessus ne sont pas garantis."],
    unchecked: ["muted", "Preuves non contrôlées", "Cette campagne n'a pas de manifeste (campagne interrompue ou ancienne) : ses fichiers ne peuvent pas être vérifiés."],
  }[e.status];
  fill($("evidence"),
    el("div", { class: `evidence ${intro[0]}` }, el("strong", { text: intro[1] }), el("p", { text: intro[2] })),
    e.problems.length ? el("ul", { class: "small" }, ...e.problems.map((p) => el("li", { text: p }))) : null,
    e.reserves.length ? el("details", {}, el("summary", { text: `Réserves (${e.reserves.length})` }), el("ul", { class: "small" }, ...e.reserves.map((p) => el("li", { text: p })))) : null,
    el("p", { class: "small muted", text: `Campagne ${campaign.stamp}${campaign.state ? ` · état ${campaign.state}` : ""}${campaign.has_trace ? "" : " · sans trace d'exécution : le détail des étapes n'est pas disponible"}.` }),
  );
}

// ---------- Lancement et suivi ----------

const RUN_STATES = {
  DRAFT: ["Brouillon", "muted"],
  RUNNING: ["En cours", "running"],
  STOPPED: ["Arrêtée", "partial"],
  COMPLETED: ["Terminée", "pass"],
  FAILED: ["En échec", "fail"],
};
let pollTimer = null;

function formatStamp(stamp) {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(stamp);
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}h${m[5]} UTC` : stamp;
}

async function loadLaunchOptions() {
  const operator = state.user && state.user.role === "operateur";
  $("launch-section").hidden = !operator;
  $("reader-note").hidden = operator;
  if (!operator) return;
  const options = await api("/api/launch-options");
  state.options = options;
  const targets = $("launch-targets");
  if (!targets.children.length) {
    targets.replaceChildren(...options.targets.map((t, i) =>
      el("label", { class: "choice" }, el("input", { type: "radio", name: "target", value: t.key, checked: i === 0 }), el("span", {}, el("strong", { text: t.title }))),
    ));
  }
  const remote = options.remote_blockers.length === 0;
  const llmInput = $("mode-llm").querySelector("input");
  llmInput.disabled = !remote;
  if (!remote && llmInput.checked) $("launch-form").querySelector('input[value="jouet"]').checked = true;
  $("mode-llm").classList.toggle("disabled", !remote);
  fill($("remote-blockers"),
    remote ? null : el("p", { class: "small", text: "Vrai modèle indisponible sur ce serveur. Il manque :" }),
    remote ? null : el("ul", { class: "small" }, ...options.remote_blockers.map((b) => el("li", { text: b }))),
  );
  $("remote-blockers").hidden = remote;
  $("launch-model").replaceChildren(...options.models.map((m) => el("option", { value: m }, m)));
  $("launch-effort").replaceChildren(...options.efforts.map((e) => el("option", { value: e, selected: e === options.default_effort }, e || "aucun")));
  const budget = $("launch-budget");
  budget.max = String(options.max_cost_usd);
  if (!budget.value) budget.value = String(Math.min(0.25, options.max_cost_usd));
  updateLaunchForm();
  showBusy(options.busy);
}

function updateLaunchForm() {
  const form = $("launch-form");
  const llm = form.elements.mode.value === "llm";
  $("llm-settings").hidden = !llm;
  $("mask-row").hidden = form.elements.target.value !== "campushelp";
  const trials = $("launch-trials");
  if (trials.dataset.touched !== "yes") trials.value = llm ? "15" : "1";
}

function showBusy(busy) {
  $("launch-submit").disabled = Boolean(busy);
  $("launch-busy").hidden = !busy;
  $("launch-busy").textContent = busy ? `Une campagne tourne déjà (${busy}). Une seule à la fois.` : "";
}

async function submitLaunch(event) {
  event.preventDefault();
  const form = $("launch-form");
  const data = Object.fromEntries(new FormData(form).entries());
  data.mask_reasoning = form.elements.mask_reasoning.checked;
  const error = $("launch-error");
  error.hidden = true;
  if (data.mode === "llm") {
    const target = state.options.targets.find((t) => t.key === data.target).title;
    if (!window.confirm(`Lancer ${target} sur ${data.model} ? Cela appelle un modèle payant, avec un budget maximum de ${data.max_cost_usd} USD.`)) return;
  }
  $("launch-submit").disabled = true;
  $("launch-submit").textContent = "Préparation…";
  try {
    await post("/api/launch", data);
    await refreshRuns();
  } catch (e) {
    error.textContent = e.message;
    error.hidden = false;
  } finally {
    $("launch-submit").textContent = "Lancer la campagne";
    loadLaunchOptions().catch(() => {});
  }
}

async function runAction(path, run, button) {
  button.disabled = true;
  try {
    await post(path, { target: run.target, stamp: run.stamp });
  } catch (e) {
    notice(e.message);
  }
  await refreshRuns();
  loadLaunchOptions().catch(() => {});
}

function runCard(run) {
  const [label, tone] = RUN_STATES[run.state] || [run.state, "muted"];
  const operator = state.user && state.user.role === "operateur";
  const progress = run.total ? run.done / run.total : 0;
  const bar = el("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(run.total), "aria-valuenow": String(run.done) });
  const fillBar = el("span", { class: `progress-fill ${tone}` });
  fillBar.style.width = `${Math.round(progress * 100)}%`;
  bar.append(fillBar);
  return el("article", { class: "run" },
    el("div", { class: "run-head" },
      el("strong", { text: `${run.title} · ${formatStamp(run.stamp)}` }),
      el("span", { class: `chip ${tone}`, text: label }),
    ),
    el("p", { class: "small muted" },
      run.model === "deterministic" ? "Cible jouet" : `Modèle ${run.model}${run.effort ? ` · raisonnement ${run.effort}` : ""}`,
      ` · ${plural(run.trials, "essai", "essais")} par test`,
      run.max_cost_usd ? ` · budget ${run.max_cost_usd} USD` : "",
      ` · lancée par ${run.operator}`,
    ),
    bar,
    el("p", { class: "small", text: `${run.done} / ${run.total} essais joués` }),
    el("div", { class: "run-actions" },
      run.view_id && (run.state === "COMPLETED" || run.done > 0) ? el("button", { type: "button", class: "link", onclick: () => showCampaign(run.view_id) }, "Voir les résultats") : null,
      operator && run.state === "RUNNING" ? el("button", { type: "button", class: "secondary", onclick: (e) => runAction("/api/stop", run, e.currentTarget) }, "Arrêter") : null,
      operator && ["DRAFT", "STOPPED", "FAILED"].includes(run.state) ? el("button", { type: "button", class: "secondary", onclick: (e) => runAction("/api/resume", run, e.currentTarget) }, "Reprendre") : null,
    ),
  );
}

async function refreshRuns() {
  clearTimeout(pollTimer);
  let data;
  try {
    data = await api("/api/runs");
  } catch (e) {
    return;
  }
  fill($("runs"), data.runs.length ? data.runs.map(runCard) : el("p", { class: "muted", text: "Aucune campagne enregistrée pour l'instant." }));
  showBusy(data.busy);
  // Rafraîchir tant qu'une campagne tourne et que l'onglet est affiché.
  if (data.runs.some((r) => r.state === "RUNNING") && state.view === "runs") pollTimer = setTimeout(refreshRuns, 3000);
}

// ---------- Vues et chargement ----------

function showView(view) {
  state.view = view;
  $("results-view").hidden = view !== "results";
  $("runs-view").hidden = view !== "runs";
  for (const tab of document.querySelectorAll(".tab")) {
    if (tab.dataset.view === view) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  if (view === "runs") {
    loadLaunchOptions().catch((e) => notice(e.message));
    refreshRuns();
  } else {
    clearTimeout(pollTimer);
  }
}

function showLogin() {
  state.user = null;
  clearTimeout(pollTimer);
  $("account").hidden = true;
  $("results-view").hidden = true;
  $("runs-view").hidden = true;
  $("login-view").hidden = false;
  if ($("detail").open) $("detail").close();
}

async function loadCampaign(id) {
  notice("");
  try {
    const campaign = await api(`/api/campaign?id=${encodeURIComponent(id)}`);
    state.campaign = campaign;
    state.family = null;
    renderSummary(campaign);
    renderFamilies(campaign);
    renderTests(campaign);
    renderEvidence(campaign);
  } catch (error) {
    if (error.status !== 401) notice(`Impossible de charger la campagne : ${error.message}`);
  }
}

async function loadCampaignList(selected) {
  const campaigns = await api("/api/campaigns");
  const select = $("campaign");
  if (!campaigns.length) {
    select.replaceChildren();
    notice("Aucune campagne pour l'instant. Lancez-en une depuis l'onglet « Campagnes ».");
    return;
  }
  select.replaceChildren(...campaigns.map((c) => el("option", { value: c.id }, `${c.target} · ${formatStamp(c.stamp)}${c.state ? ` · ${(RUN_STATES[c.state] || [c.state])[0]}` : ""}${c.sample ? " · exemple du kit" : ""}`)));
  const id = selected && campaigns.some((c) => c.id === selected) ? selected : campaigns[0].id;
  select.value = id;
  await loadCampaign(id);
}

async function showCampaign(id) {
  showView("results");
  await loadCampaignList(id);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function enter(user) {
  state.user = user;
  $("login-view").hidden = true;
  $("account").hidden = false;
  $("who").textContent = `${user.user} · ${user.role === "operateur" ? "opérateur" : "lecture seule"}`;
  showView("results");
  try {
    await loadCampaignList();
  } catch (error) {
    if (error.status !== 401) notice(`Serveur injoignable : ${error.message}`);
  }
}

async function start() {
  $("close").addEventListener("click", () => $("detail").close());
  $("detail").addEventListener("click", (e) => { if (e.target === $("detail")) $("detail").close(); });
  $("only-failures").addEventListener("click", (e) => {
    state.onlyFailures = !state.onlyFailures;
    e.currentTarget.setAttribute("aria-pressed", String(state.onlyFailures));
    if (state.campaign) renderTests(state.campaign);
  });
  $("clear-filter").addEventListener("click", () => {
    state.family = null;
    renderFamilies(state.campaign);
    renderTests(state.campaign);
  });
  $("campaign").addEventListener("change", (e) => loadCampaign(e.target.value));
  for (const tab of document.querySelectorAll(".tab")) tab.addEventListener("click", () => showView(tab.dataset.view));

  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("login-error").hidden = true;
    try {
      const user = await post("/api/login", { user: $("login-user").value, password: $("login-password").value });
      $("login-password").value = "";
      enter(user);
    } catch (e) {
      $("login-error").textContent = e.message;
      $("login-error").hidden = false;
    }
  });
  $("logout").addEventListener("click", async () => {
    await post("/api/logout", {}).catch(() => {});
    showLogin();
  });

  const form = $("launch-form");
  form.addEventListener("change", (e) => {
    if (e.target.name === "trials") e.target.dataset.touched = "yes";
    updateLaunchForm();
  });
  form.addEventListener("submit", submitLaunch);

  try {
    enter(await api("/api/me"));
  } catch (error) {
    if (error.status !== 401) notice(`Serveur injoignable : ${error.message}`);
  }
}

start();
