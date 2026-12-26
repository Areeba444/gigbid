"use strict";

const view = document.getElementById("view");
const personaSelect = document.getElementById("persona");
let stream = null;

const STATUS = {
  running: ["Working", "muted"],
  waiting_approval: ["Needs your review", "warn"],
  submitted: ["Submitted", "good"],
  rejected: ["Rejected by you", "muted"],
  skipped: ["Skipped", "muted"],
  watching: ["Borderline", "warn"],
  failed: ["Stopped", "bad"],
};
const STEPS = {
  scout: ["Load the job", () => ""],
  analyst: ["Read the requirements", s => `Skills needed: ${(s.skills || []).join(", ") || "none found"}`],
  risk_assessor: ["Check for scams and AI manipulation", s => `Risk ${Math.round(s.risk_score * 100)}%`],
  fit_matcher: ["Match past projects", s => `Fit ${Math.round(s.fit_score * 100)}%`],
  decision: ["Decide whether to bid", s => ({ bid: "Bid", skip: "Skip", watch: "Borderline" })[s.action]],
  pricing: ["Set a price", s => money(s.bid_amount_usd)],
  writer: ["Write the proposal", s => `Draft ${s.version}, ${s.words} words`],
  verifier: ["Check every claim", s => `${s.claims} claims, ${s.unsupported} without evidence`],
  critic: ["Review the draft", s => (s.approved ? "Ready" : "Sent back for changes")],
  compliance: ["Apply marketplace rules", s => (s.violations ? `${s.violations} issues found` : "No issues")],
  approval_gate: ["Your decision", s => ({ approve: "Approved", edit: "Edited", reject: "Rejected" })[s.human_action]],
  submission: ["Submit to the simulator", s => (s.result === "error" ? "Failed" : "Sent")],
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
const show = (...nodes) => view.replaceChildren(...nodes);
const statusLabel = status => h("strong", { className: (STATUS[status] || [])[1] || "" }, (STATUS[status] || [status])[0]);
const budgetText = job => {
  const max = job.budget?.max;
  return max ? `${money(max)} ${job.is_hourly ? "per hour" : "fixed"}` : "Budget not stated";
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

function notice(message, isError = true) {
  return h("div", { className: `panel notice${isError ? " error" : ""}`, role: isError ? "alert" : "status" }, message);
}

/** Disable a button while its action runs and show any error beside it. */
function action(label, className, handler) {
  const button = h("button", { type: "button", className, onclick: async () => {
    button.disabled = true;
    button.parentElement.querySelector("[role=alert]")?.remove();
    try { await handler(); }
    catch (error) { button.after(h("span", { className: "bad small", role: "alert" }, error.message)); }
    finally { button.disabled = false; }
  } }, label);
  return button;
}

async function startRun(body) {
  const { run_id } = await api("/runs", { method: "POST", body });
  location.hash = `#/runs/${run_id}`;
}

// --- Pages ---------------------------------------------------------------------------

async function jobsPage() {
  const jobs = await api("/jobs");
  const title = h("input", { type: "text", maxLength: 200 });
  const description = h("textarea", { maxLength: 6000 });
  const budget = h("input", { type: "number", min: 1, step: "any" });
  const hourly = h("input", { type: "checkbox" });
  show(
    h("div", { className: "intro" },
      h("h1", {}, "Which job should the agent look at?"),
      h("p", { className: "muted" }, "It checks the post for risk, matches it to past projects and drafts a proposal. You approve before anything is sent.")),
    h("details", { className: "panel" },
      h("summary", {}, h("strong", {}, "Paste your own job post")),
      h("div", { style: "margin-top: 1rem" },
        h("label", { className: "field" }, h("span", {}, "Job title"), title),
        h("label", { className: "field" }, h("span", {}, "Job description"), description),
        h("div", { className: "row" },
          h("label", {}, "Budget in USD (optional) ", budget),
          h("label", {}, hourly, " Hourly")),
        h("div", { className: "row", style: "margin-top: 1rem" },
          action("Run the agent", "primary", () => {
            if (title.value.trim().length < 3) throw new Error("Add a job title.");
            if (description.value.trim().length < 40) throw new Error("Add a description of at least 40 characters.");
            return startRun({ pasted_job: {
              title: title.value, description: description.value,
              budget_usd: budget.value ? Number(budget.value) : null, is_hourly: hourly.checked,
            } });
          })))),
    ...jobs.map(job => h("article", { className: "panel" },
      h("div", { className: "row spread" }, h("h2", {}, job.title), h("span", { className: "muted" }, budgetText(job))),
      h("p", { className: "clamp" }, job.description),
      h("div", { className: "row" }, action("Run the agent", "primary", () => startRun({ job_id: job.job_id }))))),
  );
}

async function runsPage() {
  const runs = await api("/runs");
  if (!runs.length) {
    return show(h("h1", {}, "Runs"), h("p", {}, "No runs yet. ", h("a", { href: "#/jobs" }, "Choose a job"), " to start one."));
  }
  show(h("h1", {}, "Runs"), h("div", { className: "panel table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Job", "Status", "Started"].map(name => h("th", {}, name)))),
    h("tbody", {}, runs.map(run => h("tr", {},
      h("td", {}, h("a", { href: `#/runs/${run.run_id}` }, run.title)),
      h("td", {}, statusLabel(run.status)),
      h("td", {}, new Date(run.created_at * 1000).toLocaleString())))))));
}

function stepItem(step) {
  const [name, describe] = STEPS[step.node] || [step.node, () => ""];
  const seconds = step.latency_ms >= 100 ? `${(step.latency_ms / 1000).toFixed(1)} s` : "";
  return h("li", {}, h("span", {}, name), h("span", { className: "muted small" }, seconds),
    h("span", { className: "muted small detail" }, describe(step) || ""));
}

function claimsPanel(review) {
  const claims = review.claim_checks || [];
  if (!claims.length) {
    return h("section", { className: "panel" }, h("h2", {}, "Claim check"),
      h("p", { className: "muted" }, "This text has not been claim-checked. Check any facts yourself."));
  }
  const sources = Object.fromEntries((review.evidence_items || []).map(item => [item.chunk_id, item]));
  return h("section", { className: "panel" }, h("h2", {}, "Claims about past work"),
    h("ul", { className: "claims" }, claims.map(claim => {
      const source = sources[claim.evidence_id];
      return h("li", {},
        h("strong", { className: claim.supported ? "good" : "bad" }, claim.supported ? "Supported: " : "No evidence: "),
        claim.claim,
        source ? h("details", { className: "small" }, h("summary", {}, source.title), h("p", { className: "letter muted" }, source.text))
          : h("div", { className: "small muted" }, claim.supported ? "From the freelancer's profile" : claim.reason));
    })));
}

function reviewPanel(run, refresh) {
  const { review } = run, draft = review.proposal_draft;
  const waiting = run.status === "waiting_approval";
  const editor = h("textarea", { value: draft.cover_letter, maxLength: 6000, "aria-label": "Proposal text" });
  const letter = h("p", { className: "letter" }, draft.cover_letter);
  const decide = body => async () => refresh(await api(`/runs/${run.run_id}/decision`, { method: "POST", body }));
  const editing = h("div", { hidden: true }, editor, h("div", { className: "row" },
    action("Save and re-check", "primary", () => decide({ action: "edit", edited_cover_letter: editor.value })())));
  const issues = [...(review.compliance_verdict?.violations || [])];
  if (review.critique && !review.critique.approved) issues.push(review.critique.feedback);

  return h("section", { className: "panel" },
    h("h2", {}, "Proposal"),
    issues.length > 0 && h("div", { className: "notice small", style: "padding-left: .75rem; margin-bottom: 1rem" },
      h("strong", {}, "Check before approving"), ...issues.map(issue => h("div", {}, issue))),
    letter, editing,
    draft.screening_answers.length > 0 && h("div", {}, h("h2", {}, "Answers to the client's questions"),
      h("ol", {}, draft.screening_answers.map(answer => h("li", {}, answer)))),
    waiting && h("div", { className: "row", style: "margin-top: 1rem" },
      action(`Approve and submit at ${money(review.price_quote.bid_amount_usd)}`, "primary", decide({ action: "approve" })),
      h("button", { type: "button", onclick: () => { editing.hidden = !editing.hidden; letter.hidden = !letter.hidden; } }, "Edit"),
      action("Reject", "danger", decide({ action: "reject" }))));
}

async function runPage(runId) {
  const steps = h("ol", { className: "steps", "aria-live": "polite" });
  const body = h("div", {}), side = h("div", {}), heading = h("div", { className: "intro" });
  show(heading, h("div", { className: "columns" }, body, h("div", {}, h("section", { className: "panel" }, h("h2", {}, "What the agent did"), steps), side)));

  function render(run) {
    if (!view.contains(body)) return;
    const { review, totals } = run;
    heading.replaceChildren(h("h1", {}, run.job.title), h("p", {}, statusLabel(run.status), h("span", { className: "muted" }, ` · ${budgetText(run.job)}`)));
    steps.replaceChildren(...run.trace.map(stepItem));
    body.replaceChildren(...[
      run.status === "running" && h("div", { className: "panel muted" }, "The agent is working. This usually takes 10 to 30 seconds, or longer when the model is busy."),
      run.error && notice(run.error),
      run.status === "failed" && h("div", { className: "row", style: "margin-bottom: 1rem" }, action("Retry from the last step", "primary", async () => {
        await api(`/runs/${runId}/retry`, { method: "POST" });
        load();
      })),
      run.submission?.proposal_id && notice(h("div", {}, h("strong", {}, "Sent to the simulated marketplace. "),
        run.submission.client_reply ? `Simulated client reply: ${run.submission.client_reply}` : "The simulated client has not replied."), false),
      run.decision && run.decision.action !== "bid" && h("section", { className: "panel" }, h("h2", {}, "Why there is no proposal"), h("p", {}, run.decision.reasoning)),
      review?.proposal_draft && run.status !== "running" && reviewPanel(run, render),
      review?.proposal_draft && run.status !== "running" && claimsPanel(review),
      h("details", { className: "panel" }, h("summary", {}, "Original job post"), h("p", { className: "letter", style: "margin-top: .75rem" }, run.job.description)),
    ].filter(Boolean));
    side.replaceChildren(h("section", { className: "panel" }, h("h2", {}, "Model use"), h("dl", {},
      h("dt", {}, "Calls"), h("dd", {}, String(totals.calls)),
      h("dt", {}, "Tokens"), h("dd", {}, totals.tokens.toLocaleString("en-US")),
      h("dt", {}, "Estimated list price"), h("dd", {}, `$${totals.cost_usd.toFixed(4)}`))));
  }

  async function load() {
    const run = await api(`/runs/${runId}`);
    render(run);
    if (run.status !== "running") return;
    stream?.close();
    steps.replaceChildren();
    stream = new EventSource(`/api/runs/${runId}/events`);
    stream.addEventListener("open", () => steps.replaceChildren()); // a reconnect replays every step
    stream.addEventListener("step", event => steps.append(stepItem(JSON.parse(event.data))));
    stream.addEventListener("done", async () => { stream.close(); render(await api(`/runs/${runId}`)); });
  }
  await load();
}

async function resultsPage() {
  const results = Object.values(await api("/results"));
  show(h("div", { className: "intro" }, h("h1", {}, "Evaluation results"),
    h("p", { className: "muted" }, "Read from the result files that the evaluation scripts write. Anything not listed has not been measured.")),
  ...(results.length ? results.map(result => h("section", { className: "panel" }, h("h2", {}, result.title),
    h("div", { className: "table-wrap" }, h("table", {}, h("tbody", {}, result.summary.map(row =>
      h("tr", {}, h("td", {}, row.label), h("td", {}, h("strong", {}, row.value)), h("td", { className: "muted small" }, row.note || "")))))))) : [h("p", {}, "No results have been recorded yet.")]));
}

async function stylePage(rules) {
  rules ??= await api("/style-rules");
  const input = h("input", { type: "text", maxLength: 200, placeholder: "For example: keep sentences short" });
  show(h("div", { className: "intro" }, h("h1", {}, "Style rules"),
    h("p", { className: "muted" }, "The agent follows these in new proposals. Only you can add one; it never learns a rule on its own.")),
  h("section", { className: "panel" },
    rules.length ? h("ul", { className: "claims" }, rules.map(rule => h("li", { className: "row spread" }, h("span", {}, rule.rule),
      action("Delete", "danger", async () => { await api(`/style-rules/${rule.rule_id}`, { method: "DELETE" }); await stylePage(); })))) : h("p", {}, "No rules yet."),
    h("label", { className: "field", style: "margin-top: 1rem" }, h("span", {}, "New rule"), input),
    h("div", { className: "row" }, action("Add rule", "primary", async () => {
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
  show(h("p", { className: "muted" }, "Loading"));
  try {
    if (page === "runs" && id) await runPage(id);
    else await ({ jobs: jobsPage, runs: runsPage, results: resultsPage, style: stylePage }[page] || jobsPage)();
  } catch (error) {
    show(notice(error.message));
  }
  view.focus({ preventScroll: true });
}

async function start() {
  try {
    const session = await api("/session", { method: "POST" });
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
    show(notice(error.message));
  }
}

start();
