"use strict";

const view = document.getElementById("view");
const personaSelect = document.getElementById("persona");
const narrow = matchMedia("(max-width: 900px)");
let stream = null;
let freelancers = [];

const STATUS = {
  running: "Working on it", waiting_approval: "Waiting for you", submitted: "Sent", rejected: "You rejected it",
  skipped: "Skipped", watching: "Borderline, not drafted", failed: "Stopped",
};
const PEOPLE_STEPS = new Set(["approval_gate", "submission"]);
const STEPS = {
  scout: ["Loaded the job", () => ""],
  analyst: ["Read the requirements", s => (s.skills || []).join(", ") || "No clear skills found"],
  risk_assessor: ["Checked for scams and AI tricks", s => (s.risk_score > 0.65 ? "Unsafe" : s.risk_score > 0.3 ? "Some doubts" : "Looks safe")],
  fit_matcher: ["Matched past projects", s => `${Math.round(s.fit_score * 100)}% of the skills proven`],
  decision: ["Decided", s => ({ bid: "Worth a bid", skip: "Skip", watch: "Borderline" })[s.action]],
  pricing: ["Set the price", s => money(s.bid_amount_usd)],
  writer: ["Wrote the letter", s => `Draft ${s.version}, ${s.words} words`],
  verifier: ["Checked each claim", s => `${s.claims} claims, ${s.unsupported} without evidence`],
  critic: ["Reviewed the draft", s => (s.approved ? "Ready" : "Sent back for changes")],
  compliance: ["Applied marketplace rules", s => (s.violations ? `${s.violations} problems` : "No problems")],
  approval_gate: ["You decided", s => ({ approve: "Approved", edit: "Edited", reject: "Rejected" })[s.human_action]],
  submission: ["Sent it", () => ""],
};

/** Build an element. Text always goes in as text, so job posts cannot inject HTML. */
function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else if (key in element) element[key] = value;
    else element.setAttribute(key, value);
  }
  element.append(...children.flat().filter(child => child != null && child !== false));
  return element;
}

const money = value => `$${Number(value).toLocaleString("en-US", { minimumFractionDigits: value % 1 ? 2 : 0, maximumFractionDigits: 2 })}`;
const show = (...nodes) => view.replaceChildren(...nodes.filter(Boolean));
const percent = value => `${(value * 100).toFixed(2)}%`;
const problem = message => h("p", { className: "danger", role: "alert" }, message);
const pageHead = (title, ...rest) => h("div", { className: "pagehead" }, h("h1", {}, title), ...rest);
/** The source data lost its line breaks. Restore them before bullets and glued-on sentences. */
const tidy = text => text.replace(/\s*([•●])\s*/g, "\n$1 ").replace(/([a-z)]{2}[.:!?])(?=[A-Z][a-z])/g, "$1\n").trim();
const budgetText = job => {
  const max = job.budget?.max;
  return max ? `${money(max)}${job.is_hourly ? " an hour" : " fixed"}` : "Budget not stated";
};

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : {},
    body: options.body && JSON.stringify(options.body),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Please check the form and try again.");
  }
  return data;
}

/** Disable a button while its action runs and show any error beside it. */
function action(label, className, handler) {
  const button = h("button", { type: "button", className, onclick: async () => {
    button.disabled = true;
    button.parentElement.querySelector("[role=alert]")?.remove();
    try { await handler(); }
    catch (error) { button.after(h("span", { className: "danger small", role: "alert" }, error.message)); }
    finally { button.disabled = false; }
  } }, label);
  return button;
}

async function startRun(body) {
  const { run_id } = await api("/runs", { method: "POST", body });
  location.hash = `#/runs/${run_id}`;
}

// --- Marking up text -------------------------------------------------------------------

const wordsOf = text => new Set(text.toLowerCase().match(/[\p{L}\p{N}%]+/gu) || []);

/** Where a quoted claim sits in the text: an exact match, or the sentence sharing most of its words. */
function locate(text, claim) {
  const exact = text.toLowerCase().indexOf(claim.toLowerCase());
  if (claim && exact >= 0) return [exact, exact + claim.length];
  const wanted = wordsOf(claim);
  let best = null, bestShare = 0.6;
  for (const match of text.matchAll(/[^.!?\n]+(?:[.!?](?=\S)[^.!?\n]+)*[.!?]*/g)) {
    const found = wordsOf(match[0]);
    const share = [...wanted].filter(word => found.has(word)).length / (wanted.size || 1);
    if (share > bestShare) {
      const indent = match[0].length - match[0].trimStart().length;
      [best, bestShare] = [[match.index + indent, match.index + match[0].length], share];
    }
  }
  return best;
}

/** Split text into plain strings and <mark> elements. `items` are {quote, className, number}. */
function markUp(text, items) {
  const spots = [];
  for (const item of items) {
    const range = locate(text, item.quote);
    if (!range) continue;
    const shared = spots.find(spot => range[0] < spot.end && range[1] > spot.start);
    if (shared) {
      shared.numbers.push(item.number);
      if (item.className) shared.className = item.className; // a problem outranks support
    } else spots.push({ start: range[0], end: range[1], className: item.className, numbers: [item.number] });
  }
  const parts = [];
  let position = 0;
  for (const spot of spots.sort((a, b) => a.start - b.start)) {
    const numbers = spot.numbers.filter(Boolean);
    parts.push(text.slice(position, spot.start),
      h("mark", { className: spot.className || "" }, text.slice(spot.start, spot.end)),
      numbers.length ? h("sup", {}, numbers.join(", ")) : "");
    position = spot.end;
  }
  return [...parts, text.slice(position)];
}

// --- Jobs ------------------------------------------------------------------------------

/** The pen circle around the chosen ad. */
function penCircle() {
  const make = name => document.createElementNS("http://www.w3.org/2000/svg", name);
  const svg = make("svg"), path = make("path");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M60 1 C22 -1.5 1.5 0 .5 38 C-.5 92 3 100.5 50 100 C97 99.5 100.5 93 99.8 48 C99 5 93 -1 34 3.5");
  svg.append(path);
  return svg;
}

function pasteForm() {
  const title = h("input", { type: "text", id: "job-title", maxLength: 200 });
  const description = h("textarea", { id: "job-text", maxLength: 6000 });
  const budget = h("input", { type: "number", id: "job-budget", min: 1, step: "any" });
  const hourly = h("input", { type: "checkbox", id: "job-hourly" });
  return [
    h("h2", {}, "Your own job post"),
    h("label", { className: "field" }, "Title", title),
    h("label", { className: "field" }, "The post", description),
    h("label", { className: "field" }, "Budget in US dollars, if stated", budget),
    h("label", { className: "field" }, hourly, " That is an hourly rate"),
    h("div", { className: "actions" }, action("Draft a proposal", "pen", () => {
      if (title.value.trim().length < 3) throw new Error("Add a title.");
      if (description.value.trim().length < 40) throw new Error("Paste at least 40 characters of the post.");
      return startRun({ pasted_job: {
        title: title.value, description: description.value,
        budget_usd: budget.value ? Number(budget.value) : null, is_hourly: hourly.checked,
      } });
    })),
  ];
}

async function jobsPage() {
  const jobs = await api("/jobs");
  const name = freelancers.find(person => person.persona_id === personaSelect.value)?.display_name;
  const chosen = h("section", { className: "chosen", "aria-live": "polite" });
  const side = h("aside", {}, chosen);
  const ads = h("div", { className: "ads" });

  function choose(button, content) {
    ads.querySelectorAll(".ad").forEach(ad => {
      ad.setAttribute("aria-pressed", String(ad === button));
      ad.querySelector("svg")?.remove();
    });
    button?.append(penCircle());
    chosen.replaceChildren(...content);
    if (!narrow.matches) side.append(chosen);
    else if (button) button.after(chosen); // on a phone the full post opens under its ad
    else ads.prepend(chosen);
    chosen.scrollTop = 0;
  }
  const fullPost = job => [
    h("h2", {}, job.title),
    h("p", {}, h("strong", {}, budgetText(job))),
    h("div", { className: "actions" }, action("Draft a proposal", "pen", () => startRun({ job_id: job.job_id }))),
    h("p", { className: "post", style: "margin-top: 1.2rem" }, tidy(job.description)),
    job.skill_tags?.length > 0 && h("p", { className: "small soft" }, `Client's tags: ${job.skill_tags.join(", ")}`),
  ].filter(Boolean);

  ads.append(...jobs.map(job => {
    const button = h("button", { type: "button", className: "ad", onclick: () => choose(button, fullPost(job)) },
      h("strong", {}, job.title), h("span", { className: "text" }, tidy(job.description)),
      h("span", { className: "price" }, budgetText(job)));
    return button;
  }));
  show(pageHead(`${jobs.length} jobs for ${name}`,
    h("button", { type: "button", onclick: () => choose(null, pasteForm()) }, "Paste a job post")),
  h("div", { className: "board" }, ads, side));
  if (jobs.length && !narrow.matches) choose(ads.firstElementChild, fullPost(jobs[0]));
}

// --- Proposals ---------------------------------------------------------------------------

async function runsPage() {
  const runs = await api("/runs");
  show(pageHead("Proposals"), runs.length
    ? h("ul", { className: "list" }, runs.map(run => h("li", {},
      h("a", { href: `#/runs/${run.run_id}` }, run.title),
      h("span", {}, h("span", { className: `state-${run.status}` }, STATUS[run.status]), " ",
        h("span", { className: "soft small" }, new Date(run.created_at * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }))))))
    : h("p", { className: "verdict" }, "Nothing here yet. ", h("a", { href: "#/jobs" }, "Pick a job"), " and the first draft appears in under a minute."));
}

/** Place steps on one time axis. Idle gaps, such as a retry the next day, are cut out. */
function timeline(trace) {
  let removed = 0, end = null, total = 0;
  const lanes = trace.filter(step => !PEOPLE_STEPS.has(step.node)).sort((a, b) => a.started_at - b.started_at).map(step => {
    end ??= step.started_at;
    if (step.started_at - end > 2) removed += step.started_at - end;
    end = Math.max(end, step.started_at + step.latency_ms / 1000);
    total = end - trace[0].started_at - removed;
    return { step, start: step.started_at - trace[0].started_at - removed, length: step.latency_ms / 1000 };
  });
  return { lanes, total: Math.max(total, 0.001) };
}

function runDetails(run) {
  const { lanes, total } = timeline(run.trace);
  const people = run.trace.filter(step => PEOPLE_STEPS.has(step.node)).map(step => ({ step }));
  return [
    h("h2", {}, run.status === "running" ? "Working" : `${total.toFixed(1)} seconds of work`),
    h("ol", { className: "lanes" }, [...lanes, ...people].map(({ step, start, length }) => {
      const [name, describe] = STEPS[step.node] || [step.node, () => ""];
      return h("li", {}, h("span", {}, name),
        h("span", { className: "track" }, length != null && h("i", { style: `left: ${percent(Math.max(0, start) / total)}; width: ${percent(length / total)}` })),
        h("span", { className: "time" }, length >= 0.1 ? `${length.toFixed(1)} s` : ""),
        h("span", { className: "said soft" }, describe(step) || ""));
    })),
    run.totals.calls > 0 && h("p", { className: "small soft" },
      `${run.totals.calls} model calls, ${run.totals.tokens.toLocaleString("en-US")} tokens, about $${run.totals.cost_usd.toFixed(4)} at list price. Bars that overlap ran at the same time.`),
  ].filter(Boolean);
}

function evidenceNotes(review, claims) {
  const sources = Object.fromEntries((review.evidence_items || []).map(item => [item.chunk_id, item]));
  if (!claims.length) {
    return h("div", {}, h("h2", {}, "Not checked"),
      h("p", {}, "No claims were checked for this text. Check any facts yourself before you approve."));
  }
  return h("div", {}, h("h2", {}, "Where the claims come from"),
    h("ol", { className: "notes", style: "margin-top: .8rem" }, claims.map((claim, index) => {
      const source = sources[claim.evidence_id];
      return h("li", { className: claim.supported ? "" : "bad" }, h("b", {}, String(index + 1)), h("div", {},
        h("strong", {}, claim.supported ? (source ? source.title : "Freelancer's profile") : "No evidence found"),
        h("div", { className: "soft" }, claim.supported ? claim.claim : claim.reason),
        source && h("details", {}, h("summary", {}, "Read the project"), h("p", { className: "post" }, source.text))));
    })));
}

function proposal(run, refresh) {
  const { review } = run, draft = review.proposal_draft, claims = review.claim_checks || [];
  const waiting = run.status === "waiting_approval";
  const letter = h("div", { className: "letter" }, markUp(draft.cover_letter, claims.map((claim, index) => (
    { quote: claim.claim, className: claim.supported ? "" : "unsupported", number: index + 1 }))));
  const editor = h("textarea", { id: "letter", className: "letter", value: draft.cover_letter, maxLength: 6000, rows: 16, hidden: true, "aria-label": "Your letter" });
  const send = body => async () => refresh(await api(`/runs/${run.run_id}/decision`, { method: "POST", body }));
  const issues = [...(review.compliance_verdict?.violations || [])];
  if (review.critique && !review.critique.approved) issues.push(review.critique.feedback);

  const gate = h("div", { className: "gate" });
  const setEditing = editing => {
    [letter.hidden, editor.hidden] = [editing, !editing];
    gate.replaceChildren(h("p", {}, editing ? "After an edit you review the letter once more." : "Nothing is sent until you approve it."),
      h("div", { className: "actions" }, ...(editing
        ? [action("Save my edit", "pen", () => send({ action: "edit", edited_cover_letter: editor.value })()),
          h("button", { type: "button", className: "link", onclick: () => setEditing(false) }, "Cancel")]
        : [action(`Approve and send at ${money(review.price_quote.bid_amount_usd)}`, "pen", send({ action: "approve" })),
          h("button", { type: "button", onclick: () => setEditing(true) }, "Edit"),
          action("Reject", "link", send({ action: "reject" }))])));
  };
  if (waiting) setEditing(false);

  return h("div", { className: "proof" }, h("section", {},
    issues.length > 0 && h("div", { className: "issues" }, h("strong", { className: "danger" }, "Look at this first"),
      issues.map(issue => h("div", {}, issue))),
    letter, editor,
    draft.screening_answers.length > 0 && h("div", { style: "margin-top: 1.5rem" }, h("h2", {}, "Answers to the client's questions"),
      h("ol", {}, draft.screening_answers.map(answer => h("li", {}, answer)))),
    waiting && gate), evidenceNotes(review, claims));
}

async function runPage(runId) {
  const head = h("div", {}), body = h("div", {}), details = h("section", { className: "run", "aria-live": "polite" });
  show(head, body, details);

  function render(run) {
    if (!view.contains(body)) return;
    const working = run.status === "running";
    const quotes = (run.ai_quotes || []).map(quote => ({ quote: tidy(quote), className: "attack" }));
    const post = h("p", { className: "post" }, markUp(tidy(run.job.description), quotes));
    head.replaceChildren(pageHead(run.job.title, h("p", { style: "margin: 0" },
      h("strong", {}, STATUS[run.status]), `, ${budgetText(run.job)}`)));
    body.replaceChildren(...[
      run.error && h("div", { className: "verdict" }, problem(run.error)),
      run.status === "failed" && h("div", { className: "actions" }, action("Continue from where it stopped", "pen", async () => {
        await api(`/runs/${runId}/retry`, { method: "POST" });
        await load();
      })),
      run.submission?.proposal_id && h("div", { className: "reply" }, run.submission.client_reply
        ? [h("p", {}, h("strong", {}, "The client replied (simulated)")), h("p", {}, run.submission.client_reply)]
        : h("p", {}, "Sent to the simulated marketplace. The client has not replied.")),
      run.decision && run.decision.action !== "bid" && h("p", { className: "verdict" }, run.decision.reasoning),
      quotes.length > 0 && h("div", {}, h("h2", { style: "margin-bottom: .6rem" }, "The post tried to steer the AI"), post),
      review(run) && proposal(run, render),
      !quotes.length && !working && h("details", { style: "margin-top: 1.5rem" }, h("summary", {}, "Read the original post"), post),
    ].filter(Boolean));
    details.replaceChildren(...runDetails(run));
  }
  const review = run => run.review?.proposal_draft && run.status !== "running";

  async function load() {
    const run = await api(`/runs/${runId}`);
    render(run);
    if (run.status !== "running") return;
    stream?.close();
    stream = new EventSource(`/api/runs/${runId}/events`);
    stream.addEventListener("open", () => { run.trace = []; }); // a reconnect replays every step
    stream.addEventListener("step", event => {
      run.trace.push(JSON.parse(event.data));
      details.replaceChildren(...runDetails(run));
    });
    stream.addEventListener("done", async () => { stream.close(); render(await api(`/runs/${runId}`)); });
  }
  await load();
}

// --- Test results and style rules ----------------------------------------------------------

function scoreRow(row) {
  const [low, high] = row.interval || [];
  return h("div", { className: "score" }, h("span", {}, row.label), h("b", {}, row.value), row.rate == null
    ? h("span", { className: "soft small" }, row.note || "")
    : h("div", { className: "bar", role: "img", "aria-label": row.note, title: row.note },
      h("i", { style: `width: ${percent(row.rate)}` }),
      h("s", { style: `left: ${percent(low)}; width: ${percent(high - low)}` })));
}

async function resultsPage() {
  const results = Object.values(await api("/results"));
  show(pageHead("How well does it work?"),
    results.length
      ? h("p", { className: "narrow", style: "margin-top: 1.2rem" }, "Black is what was measured. The blue line is the range the true rate probably falls in, given how few cases there are.")
      : h("p", { className: "verdict" }, "Nothing has been measured yet."),
    ...results.map(result => h("section", { className: "result" }, h("h2", {}, result.title),
      h("div", { className: "scores" }, result.summary.map(scoreRow)),
      h("p", { className: "small soft narrow" }, `Measured ${result.measured_at}. ${result.limits}`))));
}

async function stylePage(rules) {
  rules ??= await api("/style-rules");
  const input = h("input", { type: "text", id: "new-rule", maxLength: 200, placeholder: "Keep sentences short" });
  show(pageHead("Your style rules"), h("div", { className: "narrow" },
    h("p", { style: "margin-top: 1.2rem" }, "Every new letter follows these. Only you can add or remove them."),
    h("ul", { className: "list" }, rules.map(rule => h("li", {}, h("span", {}, rule.rule),
      action("Remove", "link", async () => { await api(`/style-rules/${rule.rule_id}`, { method: "DELETE" }); await stylePage(); })))),
    h("label", { className: "field", style: "margin-top: 1.5rem" }, "New rule", input),
    h("div", { className: "actions" }, action("Add rule", "pen", async () => {
      if (input.value.trim().length < 3) throw new Error("Write a rule first.");
      await stylePage(await api("/style-rules", { method: "POST", body: { rule: input.value } }));
    }))));
}

// --- Routing ---------------------------------------------------------------------------

async function route() {
  stream?.close();
  const [, page = "jobs", id] = location.hash.split("/");
  document.querySelectorAll("nav a").forEach(link =>
    link.getAttribute("href") === `#/${page}` ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current"));
  show(h("p", { className: "soft" }, "Loading"));
  try {
    if (page === "runs" && id) await runPage(id);
    else await ({ jobs: jobsPage, runs: runsPage, results: resultsPage, style: () => stylePage() }[page] || jobsPage)();
  } catch (error) {
    show(problem(error.message));
  }
  view.focus({ preventScroll: true });
}

async function start() {
  try {
    const session = await api("/session", { method: "POST" });
    freelancers = session.personas;
    personaSelect.append(...session.personas.map(persona =>
      h("option", { value: persona.persona_id }, `${persona.display_name}, ${persona.headline}`)));
    personaSelect.value = session.persona_id;
    personaSelect.addEventListener("change", async () => {
      await api("/persona", { method: "PUT", body: { persona_id: personaSelect.value } });
      location.hash === "#/jobs" ? route() : (location.hash = "#/jobs");
    });
    addEventListener("hashchange", route);
    await route();
  } catch (error) {
    show(problem(error.message));
  }
}

start();
