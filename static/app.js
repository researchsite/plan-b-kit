// Plan B Kit front end. Plain JS, no build step.
// All text from the server is inserted with textContent (never innerHTML) to stay safe.
// Page text comes from i18n.js (16 languages); plans and server messages stay in English.

const $ = (id) => document.getElementById(id);
const MAX_SIDE = 1024; // shrink photos before upload: faster and fewer AI tokens
let photoBlob = null;
let lastResult = null;

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const child of children.flat()) {
    if (child == null) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

// ---- language picker ----
function setupLanguage() {
  $("lang").replaceChildren(...LANGS.map(([code, name]) => el("option", { value: code }, name)));
  const start = pickLanguage();
  $("lang").value = start;
  applyLanguage(start, false);
  $("lang").addEventListener("change", () => {
    applyLanguage($("lang").value);
    if (photoBlob) $("photo-label").textContent = t("photoChange");
    if (lastResult) render(lastResult, false); // redraw the answer in the new language
  });
}

async function shrinkImage(file) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
}

$("photo").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    photoBlob = await shrinkImage(file);
  } catch {
    photoBlob = file; // some browsers can't decode HEIC in canvas; send as-is
  }
  $("preview").src = URL.createObjectURL(photoBlob);
  $("preview").removeAttribute("data-i18n-alt");
  $("preview").alt = "";
  $("preview").classList.remove("is-placeholder");
  $("photo-label").removeAttribute("data-i18n");
  $("photo-label").textContent = t("photoChange");
  $("photo-remove").hidden = false;
});

// Without this the old photo kept being sent along with new text, and the photo won.
function clearPhoto() {
  photoBlob = null;
  $("photo").value = "";
  $("preview").src = "/static/placeholder.svg";
  $("preview").setAttribute("data-i18n-alt", "preview");
  $("preview").alt = t("preview");
  $("preview").classList.add("is-placeholder");
  $("photo-label").setAttribute("data-i18n", "photo");
  $("photo-label").textContent = t("photo");
  $("photo-remove").hidden = true;
}
$("photo-remove").addEventListener("click", clearPhoto);

let libraryOn = false;       // true once the Library has listed parts
let lastInput = { photo: false, note: "", picked: false };
let pickedPart = "";         // the note text a picked part filled in, to tell it from typed text

// ---- live "what I'm doing" tracker (each line is a real step the server reported) ----
let stepStart = 0;

function resetSteps() {
  $("steps").replaceChildren();
  $("tracker").hidden = false;
  $("tracker").classList.add("running");
}

function closeActive(state) {
  const seconds = ((Date.now() - stepStart) / 1000).toFixed(1);
  $("steps").querySelectorAll("li.active").forEach((li) => {
    li.classList.replace("active", state);
    if (state === "done") li.append(el("span", { class: "took" }, `${seconds} s`));
  });
}

function addStep(text) {
  closeActive("done");
  stepStart = Date.now();
  $("steps").append(el("li", { class: "active" }, el("span", { class: "step-text" }, text)));
}

function finishSteps(ok) {
  closeActive(ok ? "done" : "failed");
  $("tracker").classList.remove("running");
}

async function readStream(response, onStep) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, cut).trim();
      buffer = buffer.slice(cut + 1);
      if (!line) continue;
      const event = JSON.parse(line);
      if (event.event === "step") onStep(event.text);
      else if (event.event === "result") result = event.data;
      else if (event.event === "error") throw new Error(event.detail || t("errGeneric"));
    }
  }
  if (!result) throw new Error(t("errNoAnswer"));
  return result;
}

$("go").addEventListener("click", async () => {
  const note = $("note").value.trim();
  if (!photoBlob && !note) {
    $("status").textContent = t("needInput");
    return;
  }
  const form = new FormData();
  if (photoBlob) form.append("image", photoBlob, "job.jpg");
  form.append("note", note);
  lastInput = { photo: Boolean(photoBlob), note, picked: Boolean(pickedPart) && note === pickedPart };

  $("go").disabled = true;
  $("status").textContent = "";
  // The scan animation is for photos only; a typed description just shows the steps.
  $("input-card").classList.toggle("scanning", Boolean(photoBlob));
  resetSteps();
  addStep(photoBlob ? t("sendPhoto") : t("sendText"));
  // The free host sleeps when quiet; say so instead of leaving the first visitor guessing.
  const wakeTimer = setTimeout(() => { $("status").textContent = t("wakeHint"); }, 6000);
  try {
    const response = await fetch("/api/analyze/stream", { method: "POST", body: form });
    clearTimeout(wakeTimer);
    $("status").textContent = "";
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || t("errGeneric"));
    }
    const data = await readStream(response, addStep);
    finishSteps(true);
    lastResult = data;
    render(data);
    clearPhoto(); // one photo = one job; a new description must not be sent with the old photo
  } catch (error) {
    clearTimeout(wakeTimer);
    finishSteps(false);
    $("status").textContent = error.message;
  } finally {
    $("go").disabled = false;
    $("input-card").classList.remove("scanning");
  }
});

function sourcePill(data) {
  if (data.source === "ai") return el("span", { class: "pill ai" }, t("ai"));
  if (data.plan.verified) return el("span", { class: "pill ok" }, t("human"));
  return el("span", { class: "pill draft" }, t("draft"));
}

function shoppingList(plan) {
  const lines = [`${t("listTitle")}: ${plan.name}`, "", `${t("tools")}:`];
  plan.tools.forEach((x) => lines.push("- " + x));
  lines.push("", `${t("materials")}:`);
  plan.materials.forEach((m) => lines.push("- " + m));
  lines.push("", `${t("listPlanB")}:`);
  plan.goes_wrong.forEach((g) => lines.push("- " + g.plan_b_tool));
  return lines.join("\n");
}

function sendFeedback(helpful) {
  const jobId = lastResult?.plan?.id || lastResult?.source || "unknown";
  fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId, helpful }),
  }).catch(() => {});
  $("feedback-row").replaceChildren(el("span", { class: "small" }, t("thanks")));
}

function renderBadge(telemetry) {
  if (!telemetry?.length) return;
  const total = telemetry.reduce((sum, x) => sum + x.latency_ms, 0);
  const model = telemetry[0].model;
  // The offline mock is never presented as a real model run.
  $("model-badge").textContent = model === "mock-llm"
    ? `SIMULATED (offline mock) · ${total} ms`
    : `${model} · ${total} ms`;
  $("model-badge").hidden = false;
}

// Links only when the address is https; anything else is shown as plain text.
function safeLink(text, href) {
  if (typeof href === "string" && href.startsWith("https://")) {
    return el("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);
  }
  return el("span", {}, text);
}

function matchedFrom() {
  if (lastInput.picked) return "the part you picked";
  if (lastInput.photo && lastInput.note) return "your photo and what you wrote";
  return lastInput.photo ? "your photo" : "what you wrote";
}

function noLibraryHint() {
  return el("div", { class: "panel hint" },
    el("strong", {}, "📚 Want part-specific community tips?"),
    el("p", { class: "small" },
      "They need a specific part, such as a brand and model. I didn't find one in " +
      (lastInput.photo ? "your photo or " : "") + "what you wrote. Type a brand and model (like “Moen 1222”) or pick your part."),
    el("button", { class: "secondary", type: "button", onclick: () => $("parts-dialog").showModal() }, "Pick your part"));
}

function libraryCard(lib) {
  const first = lib.fixtures[0];
  if (lib.ambiguous) {
    return el("div", { class: "panel library" },
      el("h3", {}, "📚 " + lib.label),
      el("p", { class: "small" }, `Matched from ${matchedFrom()}.`),
      el("p", {}, "These parts might be yours. Check the model on your fixture, then read what goes wrong:"),
      el("ul", { class: "list" }, lib.fixtures.map((f) => el("li", {}, safeLink(f.part, f.url)))));
  }
  const items = lib.highlights.map((h) => el("div", { class: "lib-item" },
    el("strong", {}, h.title),
    el("div", { class: "stop" }, "Point of no return: " + h.point_of_no_return),
    h.plan_b_steps.length ? el("ol", { class: "list" }, h.plan_b_steps.map((s) => el("li", {}, s))) : null,
    h.rescue_tools.length ? el("p", { class: "small" }, "🛟 Rescue tools: " + h.rescue_tools.join("; ")) : null,
    h.sources.length ? el("p", { class: "small credit" }, "Credit: ",
      h.sources.map((s, i) => el("span", {}, i ? "; " : "",
        safeLink(s.source_title, s.source_url), ` by ${s.source_author} (${s.source_license})`))) : null));
  const license = lib.license || {};
  return el("div", { class: "panel library" },
    el("h3", {}, "📚 " + lib.label),
    el("p", { class: "small" }, `Matched from ${matchedFrom()}. These tips are for this specific part.`),
    el("p", {}, el("strong", {}, first.part),
      first.part_number_verified ? ` (part ${first.oem_part_number})`
        : " (unverified part number, check with the maker)"),
    items,
    license.stop_and_call_pro?.length
      ? el("div", {}, el("strong", {}, "Stop and call a pro if:"),
          el("ul", { class: "list" }, license.stop_and_call_pro.map((s) => el("li", {}, s))))
      : null,
    el("p", {}, safeLink("See the full part", first.url)),
    el("p", { class: "small" }, license.required_notice || ""),
    el("p", { class: "small" }, license.disclaimer || ""));
}

// "Know your part?" is a pop-up so it never pushes the page down. Hidden when the Library is off.
function renderParts(parts) {
  if (!parts.length) return;
  libraryOn = true;
  const topics = ["All", ...new Set(parts.map((p) => p.topic))];
  let topic = "All";
  const dialog = $("parts-dialog");

  function draw() {
    $("topics").replaceChildren(...topics.map((x) => {
      const b = el("button", { class: "chip", type: "button", "aria-pressed": String(x === topic) }, x);
      b.addEventListener("click", () => { topic = x; draw(); });
      return b;
    }));
    $("part-chips").replaceChildren(...parts.filter((p) => topic === "All" || p.topic === topic).map((p) => {
      const b = el("button", { class: "chip part", type: "button" }, p.label);
      b.addEventListener("click", () => {
        pickedPart = p.query;
        $("note").value = p.query;
        $("status").textContent = t("partPicked");
        dialog.close();
        $("go").focus();
      });
      return b;
    }));
  }
  draw();
  $("parts-open").hidden = false;
  $("parts-open").addEventListener("click", () => dialog.showModal());
  $("parts-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); }); // click outside
}

fetch("/api/library/parts").then((r) => r.json()).then(renderParts).catch(() => {});

fetch("/api/health").then((r) => r.json()).then((h) => {
  if (h.library?.enabled && h.library.credits_url) {
    $("credits").replaceChildren(" · ", safeLink("Library credits", h.library.credits_url));
  }
}).catch(() => {});

// ---- the answer: a briefing, a "pack your rescues" bar, snag cards, checklists, the stop line ----
function checklist(items) {
  return el("ul", { class: "ticks" }, items.map((text) =>
    el("li", {}, el("label", { class: "tick" }, el("input", { type: "checkbox" }), el("span", {}, text)))));
}

function stat(number, label) {
  return el("div", { class: "stat" }, el("b", {}, String(number)), el("span", {}, label));
}

function render(data, scroll = true) {
  const box = $("result");
  box.replaceChildren();
  box.hidden = false;
  renderBadge(data.telemetry);

  if (data.status === "stop") {
    box.append(el("div", { class: "panel stop-screen" },
      el("div", { class: "stop-icon", "aria-hidden": "true" }, "🚦"),
      el("h2", {}, t("stopTitle")),
      data.what_i_see ? el("p", {}, data.what_i_see) : null,
      el("div", { class: "stop" }, data.stop_reason),
      data.stop_hint ? el("p", { class: "small" }, data.stop_hint) : null));
    if (scroll) box.scrollIntoView({ behavior: "smooth" });
    return;
  }

  const plan = data.plan;
  const total = plan.goes_wrong.length;

  // Pack bar: one segment per Plan B tool, filled as the person taps "Pack it".
  const segments = plan.goes_wrong.map(() => el("i"));
  const packText = el("span", { class: "pack-text" }, t("rProgress", { n: 0, total }));
  const pack = el("div", { class: "pack", role: "status" }, packText, el("div", { class: "segs" }, segments));

  function updatePack() {
    const covered = [...snagCards].filter((c) => c.classList.contains("covered")).length;
    segments.forEach((s, i) => s.classList.toggle("on", i < covered));
    const done = covered === total;
    pack.classList.toggle("done", done);
    packText.textContent = done ? t("rReady") : t("rProgress", { n: covered, total });
  }

  const snagCards = plan.goes_wrong.map((g, i) => {
    const button = el("button", { class: "cover", "aria-pressed": "false" }, t("pack"));
    const card = el("article", { class: "snag", style: `--i:${i}` },
      el("div", { class: "snag-top" },
        el("span", { class: "num", "aria-hidden": "true" }, String(i + 1)),
        el("strong", {}, g.problem)),
      el("div", { class: "hp", "aria-hidden": "true" }, el("i")),
      g.why ? el("p", { class: "why" }, g.why) : null,
      el("div", { class: "rescue" },
        el("span", { class: "tag" }, "🛟 " + t("planB")),
        el("strong", {}, g.plan_b_tool),
        g.tip ? el("p", {}, g.tip) : null),
      button);
    button.addEventListener("click", () => {
      const on = card.classList.toggle("covered");
      button.setAttribute("aria-pressed", String(on));
      button.textContent = on ? t("packed") : t("pack");
      updatePack();
    });
    return card;
  });

  const unsure = data.status === "unsure"
    ? t("unsure", { what: data.what_i_see })
    : data.what_i_see;

  const card = el("div", { class: "panel result-card" },
    el("div", { class: "brief" },
      el("div", { class: "brief-tags" },
        sourcePill(data),
        el("span", { class: "pill" }, plan.difficulty),
        el("span", { class: "pill" }, "⏱ " + plan.time)),
      el("h2", {}, plan.name),
      unsure ? el("p", { class: "seen" }, unsure) : null,
      currentLang !== "en" ? el("p", { class: "small" }, t("englishNote")) : null,
      el("div", { class: "stats" },
        stat(total, t("statSnags")), stat(plan.tools.length, t("statTools")), stat(plan.materials.length, t("statMaterials")))),
    el("h3", {}, "⚠️ " + t("rSnags")),
    el("p", { class: "small" }, t("rSnagsHelp")),
    pack,
    snagCards,
    el("h3", {}, "🧰 " + t("tools")),
    checklist(plan.tools),
    el("h3", {}, "🔩 " + t("materials")),
    checklist(plan.materials),
    el("h3", {}, "🚦 " + t("stopPro")),
    el("div", { class: "stop" }, plan.stop_and_call_pro),
    el("div", { class: "actions" },
      el("button", { class: "primary copy", onclick: async (e) => {
        await navigator.clipboard.writeText(shoppingList(plan));
        e.target.textContent = t("copied");
      } }, t("copy"))),
    el("div", { class: "actions", id: "feedback-row" },
      el("span", { class: "small" }, t("helped")),
      el("button", { class: "secondary", onclick: () => sendFeedback(true) }, "👍"),
      el("button", { class: "secondary", onclick: () => sendFeedback(false) }, "👎")));
  box.append(card);
  if (data.library) box.append(libraryCard(data.library));
  else if (libraryOn) box.append(noLibraryHint());
  if (scroll) box.scrollIntoView({ behavior: "smooth" });
}

setupLanguage();
