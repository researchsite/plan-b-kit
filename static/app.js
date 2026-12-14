// Plan B Kit front end. Plain JS, no build step.
// All text from the server is inserted with textContent (never innerHTML) to stay safe.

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
  $("preview").alt = "Your photo";
  $("preview").classList.remove("is-placeholder");
  $("photo-label").textContent = "Change photo";
});

let libraryOn = false;       // true once the Library has listed parts
let lastInput = { photo: false, note: "", picked: false };
let pickedPart = "";         // the note text a picked part filled in, to tell it from typed text

// ---- live "what I'm doing" steps (each line is a real step the server reported) ----
function resetSteps() {
  $("steps").replaceChildren();
  $("steps").hidden = false;
}

function addStep(text) {
  const list = $("steps");
  list.querySelectorAll("li.active").forEach((li) => li.classList.replace("active", "done"));
  list.append(el("li", { class: "active" }, text));
}

function finishSteps(ok) {
  $("steps").querySelectorAll("li.active").forEach((li) => li.classList.replace("active", ok ? "done" : "failed"));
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
      else if (event.event === "error") throw new Error(event.detail || "Something went wrong.");
    }
  }
  if (!result) throw new Error("The answer did not arrive. Please try again.");
  return result;
}

$("go").addEventListener("click", async () => {
  const note = $("note").value.trim();
  if (!photoBlob && !note) {
    $("status").textContent = "Add a photo or describe the job first.";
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
  addStep(photoBlob ? "Sending your photo (already shrunk to save time)" : "Sending your description");
  try {
    const response = await fetch("/api/analyze/stream", { method: "POST", body: form });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || "Something went wrong.");
    }
    const data = await readStream(response, addStep);
    finishSteps(true);
    lastResult = data;
    render(data);
  } catch (error) {
    finishSteps(false);
    $("status").textContent = error.message;
  } finally {
    $("go").disabled = false;
    $("input-card").classList.remove("scanning");
  }
});

function sourcePill(data) {
  if (data.source === "ai") return el("span", { class: "pill ai" }, "AI-generated: double-check");
  if (data.plan.verified) return el("span", { class: "pill ok" }, "✓ Checked by a human");
  return el("span", { class: "pill draft" }, "Draft list");
}

function shoppingList(plan) {
  const lines = ["PLAN B KIT shopping list: " + plan.name, "", "Tools:"];
  plan.tools.forEach((t) => lines.push("- " + t));
  lines.push("", "Materials:");
  plan.materials.forEach((m) => lines.push("- " + m));
  lines.push("", "Plan B (buy now, return if unused):");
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
  $("feedback-row").replaceChildren(el("span", { class: "small" }, "Thanks! This shapes the next version."));
}

function renderBadge(telemetry) {
  if (!telemetry?.length) return;
  const total = telemetry.reduce((sum, t) => sum + t.latency_ms, 0);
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
    $("topics").replaceChildren(...topics.map((t) => {
      const b = el("button", { class: "chip", type: "button", "aria-pressed": String(t === topic) }, t);
      b.addEventListener("click", () => { topic = t; draw(); });
      return b;
    }));
    $("part-chips").replaceChildren(...parts.filter((p) => topic === "All" || p.topic === topic).map((p) => {
      const b = el("button", { class: "chip part", type: "button" }, p.label);
      b.addEventListener("click", () => {
        pickedPart = p.query;
        $("note").value = p.query;
        $("status").textContent = "Part picked. Tap “Get my Plan B” (a photo is optional).";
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

function render(data) {
  const box = $("result");
  box.replaceChildren();
  box.hidden = false;
  renderBadge(data.telemetry);

  if (data.status === "stop") {
    box.append(el("div", { class: "panel stop-screen" },
      el("h2", {}, "🚦 Stop: call a pro for this one"),
      el("p", {}, data.what_i_see),
      el("div", { class: "stop" }, data.stop_reason),
      data.stop_hint ? el("p", { class: "small" }, data.stop_hint) : null));
    return;
  }

  const plan = data.plan;
  const total = plan.goes_wrong.length;
  const progressText = el("span", {}, `Snags covered: 0 of ${total}`);
  const progressFill = el("div", { class: "fill" });
  const progress = el("div", { class: "progress", role: "status" },
    progressText, el("div", { class: "track" }, progressFill));

  function updateProgress() {
    const covered = card.querySelectorAll(".snag.covered").length;
    progressFill.style.width = `${(covered / total) * 100}%`;
    const done = covered === total;
    progress.classList.toggle("done", done);
    progressText.textContent = done
      ? "You're ready. Plan B is in the cart ✓"
      : `Snags covered: ${covered} of ${total}`;
  }

  const snags = plan.goes_wrong.map((g, i) => {
    const button = el("button", { class: "cover", "aria-pressed": "false" }, "I'll bring this");
    const snag = el("article", { class: "snag", style: `--i:${i}` },
      el("div", { class: "snag-top" }, el("span", { "aria-hidden": "true" }, "⚠️"), el("strong", {}, g.problem)),
      el("div", { class: "hp", "aria-hidden": "true" }, el("i")),
      el("div", { class: "small" }, g.why),
      el("div", { class: "powerup" },
        el("span", { class: "tag" }, "🛟 Plan B"), el("strong", {}, g.plan_b_tool)),
      el("div", {}, g.tip),
      button);
    button.addEventListener("click", () => {
      const on = snag.classList.toggle("covered");
      button.setAttribute("aria-pressed", String(on));
      button.textContent = on ? "Covered ✓" : "I'll bring this";
      updateProgress();
    });
    return snag;
  });

  const card = el("div", { class: "panel" },
    el("h2", {}, plan.name),
    el("p", { class: "meta" }, sourcePill(data), `${plan.difficulty} · ${plan.time}`),
    data.status === "unsure"
      ? el("p", { class: "small" }, `Not 100% sure from the photo. I think: ${data.what_i_see} Add a note if this is wrong.`)
      : el("p", { class: "small" }, data.what_i_see),
    el("h3", {}, "⚠️ What usually goes wrong"),
    el("p", { class: "small" }, "Tap “I'll bring this” for each Plan B tool you'll pick up on the same trip."),
    progress,
    snags,
    el("h3", {}, "🧰 Tools"),
    el("ul", { class: "list" }, plan.tools.map((t) => el("li", {}, t))),
    el("h3", {}, "🔩 Materials"),
    el("ul", { class: "list" }, plan.materials.map((m) => el("li", {}, m))),
    el("h3", {}, "🚦 Stop and call a pro if…"),
    el("div", { class: "stop" }, plan.stop_and_call_pro),
    el("div", { class: "actions" },
      el("button", { class: "secondary", onclick: async (e) => {
        await navigator.clipboard.writeText(shoppingList(plan));
        e.target.textContent = "Copied ✓";
      } }, "📋 Copy shopping list")),
    el("div", { class: "actions", id: "feedback-row" },
      el("span", { class: "small" }, "Did the Plan B help?"),
      el("button", { class: "secondary", onclick: () => sendFeedback(true) }, "👍"),
      el("button", { class: "secondary", onclick: () => sendFeedback(false) }, "👎")));
  box.append(card);
  if (data.library) box.append(libraryCard(data.library));
  else if (libraryOn) box.append(noLibraryHint());
  box.scrollIntoView({ behavior: "smooth" });
}
