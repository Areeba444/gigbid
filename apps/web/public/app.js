"use strict";

const view = document.getElementById("view");
const personaSelect = document.getElementById("persona");
const narrow = matchMedia("(max-width: 900px)");
let stream = null;
let freelancers = [];
const OWN = "own"; // the visitor's own profile

const STATUS = {
  running: "Working on it", waiting_approval: "Waiting for you", submitted: "Sent", approved: "Approved, ready for you to send", rejected: "You rejected it",
  recorded: "A recorded example", skipped: "Skipped", watching: "Borderline, not drafted", failed: "Stopped",
};
const PEOPLE_STEPS = new Set(["overrule", "approval_gate", "submission"]);
const STEPS = {
  scout: ["Loaded the job", () => ""],
  analyst: ["Read the requirements", s => (s.skills || []).join(", ") || "No clear skills found"],
  risk_assessor: ["Checked for scams and AI tricks", s => (s.risk_score > 0.65 ? "Unsafe" : s.risk_score > 0.3 ? "Some doubts" : "Looks safe")],
  fit_matcher: ["Matched past projects", s => `${Math.round(s.fit_score * 100)}% of the skills proven`],
  decision: ["Decided", s => ({ bid: "Worth a bid", skip: "Skip", watch: "Borderline" })[s.action]],
  overrule: ["You overruled it", () => "Draft it anyway"],
  pricing: ["Set the price", s => money(s.bid_amount_usd)],
  writer: ["Wrote the letter", s => `Draft ${s.version}, ${s.words} words`],
  verifier: ["Checked each claim", s => `${s.claims} claims, ${s.unsupported} without evidence`],
  critic: ["Reviewed the draft", s => (s.approved ? "Ready" : "Sent back for changes")],
  compliance: ["Applied marketplace rules", s => (s.violations ? `${s.violations} problems` : "No problems")],
  approval_gate: ["You decided", s => ({ approve: "Approved", edit: "Edited", reject: "Rejected" })[s.human_action]],
  submission: ["Finished", s => (s.result === "ready_to_copy" ? "Ready for you to send" : "Sent to the simulator")],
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
const pageHead = (title, ...rest) => h("div", { className: "pagehead" }, title instanceof Node ? title : h("h1", {}, title), ...rest);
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
    const wrong = Array.isArray(data.detail) && data.detail[0];
    throw new Error(typeof data.detail === "string" ? data.detail
      : wrong ? `Please check the form. ${wrong.loc.slice(1).map(part => (typeof part === "number" ? part + 1 : part)).join(" ").replaceAll("_", " ")}: ${wrong.msg}`
        : "Please check the form and try again.");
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

/** Explains the app to someone who has just followed a link here. */
function intro() {
  return h("section", { className: "intro" },
    h("div", {}, h("h1", {}, "Proposals backed by work you really did"),
      h("p", {}, "GigBid reads a freelance job post, warns you about scams, and drafts a proposal, checking each claim against your past projects. You approve every word.")),
    h("div", { className: "actions" },
      h("a", { className: "button", href: "#/example/proposal" }, "See a finished proposal"),
      h("a", { href: "#/example/attack" }, "See it catch a trick"),
      h("a", { href: "#/profile" }, "Use my own work")));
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
  const own = personaSelect.value === OWN;
  const title = own ? "Bid on a real job, or try a sample" : `${jobs.length} sample jobs for ${name}`;
  show(!own && intro(), pageHead(own ? title : h("h2", {}, title),
    h("button", { type: "button", onclick: () => choose(null, pasteForm()) }, "Paste a job post")),
  h("div", { className: "board" }, ads, side));
  if (own) choose(null, pasteForm());
  else if (jobs.length && !narrow.matches) choose(ads.firstElementChild, fullPost(jobs[0]));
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
        h("strong", {}, claim.supported ? (source ? source.title : "Your profile details") : "No evidence found"),
        h("div", { className: "soft" }, claim.supported ? claim.claim : claim.reason),
        source && h("details", {}, h("summary", {}, "Read the project"), h("p", { className: "post" }, source.text))));
    })));
}

function proposal(run, refresh) {
  const { review } = run, draft = review.proposal_draft, claims = review.claim_checks || [];
  const waiting = run.status === "waiting_approval";
  const real = run.job.category === "pasted"; // from another site, so the person sends it there
  const letter = h("div", { className: "letter" }, markUp(draft.cover_letter, claims.map((claim, index) => (
    { quote: claim.claim, className: claim.supported ? "" : "unsupported", number: index + 1 }))));
  const editor = h("textarea", { id: "letter", className: "letter", value: draft.cover_letter, maxLength: 6000, rows: 16, hidden: true, "aria-label": "Your letter" });
  const send = body => async () => refresh(await api(`/runs/${run.run_id}/decision`, { method: "POST", body }));
  const issues = [...(review.compliance_verdict?.violations || [])];
  if (review.critique && !review.critique.approved) issues.push(review.critique.feedback);

  const copyText = [draft.cover_letter, ...draft.screening_answers].join("\n\n");
  const copy = action("Copy letter", waiting ? "link" : real ? "pen" : "", async () => {
    try { await navigator.clipboard.writeText(copyText); }
    catch { throw new Error("Your browser blocked copying. Select the text instead."); }
    copy.textContent = "Copied";
    setTimeout(() => { copy.textContent = "Copy letter"; }, 2000);
  });

  const gate = h("div", { className: "gate" });
  const setEditing = editing => {
    [letter.hidden, editor.hidden] = [editing, !editing];
    gate.replaceChildren(h("p", {}, editing ? "After an edit you review the letter once more." : real ? "Approve it, then copy it and send it on the site where you found the job."
      : "Nothing is sent until you approve it."),
      h("div", { className: "actions" }, ...(editing
        ? [action("Save my edit", "pen", () => send({ action: "edit", edited_cover_letter: editor.value })()),
          h("button", { type: "button", className: "link", onclick: () => setEditing(false) }, "Cancel")]
        : [action(`${real ? "Approve" : "Approve and send"} at ${money(review.price_quote.bid_amount_usd)}`, "pen", send({ action: "approve" })),
          h("button", { type: "button", onclick: () => setEditing(true) }, "Edit"),
          copy, action("Reject", "link", send({ action: "reject" }))])));
  };
  if (waiting) setEditing(false);

  return h("div", { className: "proof" }, h("section", {},
    issues.length > 0 && h("div", { className: "issues" }, h("strong", { className: "danger" }, "Look at this first"),
      issues.map(issue => h("div", {}, issue))),
    letter, editor,
    draft.screening_answers.length > 0 && h("div", { style: "margin-top: 1.5rem" }, h("h2", {}, "Answers to the client's questions"),
      h("ol", {}, draft.screening_answers.map(answer => h("li", {}, answer)))),
    waiting ? gate : h("div", { className: "actions", style: "margin-top: 1.5rem" }, copy)), evidenceNotes(review, claims));
}

/** `recorded` names a saved real run, which costs no model calls to show. */
async function runPage(runId, recorded) {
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
      recorded && h("p", { className: "soft", style: "margin: 1.2rem 0 0" },
        `A real run, recorded on ${run.recorded_on} for a made-up freelancer. `, h("a", { href: "#/jobs" }, "Try a job yourself")),
      run.error && h("div", { className: "verdict" }, problem(run.error)),
      run.status === "failed" && h("div", { className: "actions" }, action("Continue from where it stopped", "pen", async () => {
        await api(`/runs/${runId}/retry`, { method: "POST" });
        await load();
      })),
      run.status === "approved" && h("div", { className: "reply" },
        h("p", {}, h("strong", {}, `Approved at ${money(run.review.price_quote.bid_amount_usd)}.`), " Copy the letter and send it on the site where you found the job.")),
      run.submission?.proposal_id && h("div", { className: "reply" }, run.submission.client_reply
        ? [h("p", {}, h("strong", {}, "The client replied (simulated)")), h("p", {}, run.submission.client_reply)]
        : h("p", {}, "Sent to the simulated marketplace. The client has not replied.")),
      run.decision && run.decision.action !== "bid" && h("p", { className: "verdict" }, run.decision.reasoning),
      run.can_overrule && ["skipped", "watching"].includes(run.status) && h("div", {},
        h("p", { className: "soft" }, "This is only advice. If you want the job, the agent can still write a draft for you to check."),
        h("div", { className: "actions" }, action("Draft it anyway", "pen", async () => {
          await api(`/runs/${runId}/draft`, { method: "POST" });
          await load();
        }))),
      run.decision?.overruled && !working && h("p", { className: "soft", style: "margin: 1.2rem 0 0" },
        `You chose to draft this. The agent advised against it: ${run.decision.reasoning}`),
      quotes.length > 0 && h("div", {}, h("h2", { style: "margin-bottom: .6rem" }, "The post tried to steer the AI"), post),
      review(run) && proposal(run, render),
      !quotes.length && !working && h("details", { style: "margin-top: 1.5rem" }, h("summary", {}, "Read the original post"), post),
    ].filter(Boolean));
    details.replaceChildren(...runDetails(run));
  }
  const review = run => run.review?.proposal_draft && run.status !== "running";

  if (recorded) {
    const response = await fetch(`/static/examples/${recorded}.json`);
    if (!response.ok) throw new Error("That example does not exist.");
    render(await response.json());
    return;
  }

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

// --- My profile ----------------------------------------------------------------------------

const BLANK = { display_name: "", headline: "", bio: "", skills: [], hourly_rate_usd: "", minimum_project_budget_usd: "", projects: [] };
const splitList = text => text.split(/[,\n]/).map(part => part.trim()).filter(Boolean);

/** The free server can lose its data, so this browser keeps a copy of the profile. */
const backup = {
  read() { try { return JSON.parse(localStorage.getItem("gigbid-profile")); } catch { return null; } },
  write(profile) { try { localStorage.setItem("gigbid-profile", JSON.stringify(profile)); } catch { /* storage is off */ } },
  clear() { try { localStorage.removeItem("gigbid-profile"); } catch { /* storage is off */ } },
};

function field(label, value, options = {}) {
  const { long, hint, ...props } = options;
  const input = h(long ? "textarea" : "input", { ...(long ? { className: "short" } : { type: "text" }), ...props, value: value ?? "" });
  return { input, element: h("label", { className: "field" }, label, hint && h("span", { className: "soft small", style: "font-weight: 400" }, ` ${hint}`), input) };
}

function projectFields(project = {}) {
  const parts = {
    title: field("Project name", project.title, { required: true, minLength: 3, maxLength: 120 }),
    description: field("What you did", project.description, { long: true, required: true, minLength: 20, maxLength: 1200, hint: "Letters can only claim what is written here." }),
    result: field("Result, if you can prove one", project.result, { maxLength: 300, placeholder: "Cut report time from 3 hours to 10 minutes" }),
    skills: field("Skills used", (project.skills || []).join(", "), { maxLength: 800, hint: "Separate with commas." }),
  };
  const element = h("fieldset", { "aria-label": "Project" }, Object.values(parts).map(part => part.element),
    h("button", { type: "button", className: "link", onclick: () => element.remove() }, "Remove this project"));
  element.read = () => ({
    title: parts.title.input.value, description: parts.description.input.value,
    result: parts.result.input.value, skills: splitList(parts.skills.input.value),
  });
  return element;
}

async function profilePage(suggested, warnings = []) {
  const { profile: saved } = await api("/profile");
  const profile = { ...BLANK, ...saved, ...suggested };
  const top = {
    display_name: field("Your name", profile.display_name, { required: true, minLength: 2, maxLength: 80 }),
    headline: field("What you do", profile.headline, { required: true, minLength: 3, maxLength: 120, placeholder: "Python developer, data and AI" }),
    bio: field("About your experience", profile.bio, { long: true, maxLength: 1500 }),
    skills: field("Your skills", profile.skills.join(", "), { required: true, maxLength: 1600, hint: "Separate with commas." }),
  };
  const rates = {
    hourly_rate_usd: field("Lowest hourly rate, in US dollars", profile.hourly_rate_usd, { type: "number", required: true, min: 1, max: 1000, step: "any" }),
    minimum_project_budget_usd: field("Smallest project you take, in US dollars", profile.minimum_project_budget_usd, { type: "number", required: true, min: 1, max: 100000, step: "any" }),
  };
  const projects = h("div", {}, (profile.projects.length ? profile.projects : [{}]).map(projectFields));
  const read = () => ({
    display_name: top.display_name.input.value, headline: top.headline.input.value, bio: top.bio.input.value,
    skills: splitList(top.skills.input.value),
    hourly_rate_usd: Number(rates.hourly_rate_usd.input.value),
    minimum_project_budget_usd: Number(rates.minimum_project_budget_usd.input.value),
    projects: [...projects.children].map(element => element.read()),
  });
  const form = h("form", { onsubmit: event => event.preventDefault() },
    h("h2", { style: "margin-bottom: 1rem" }, "About you"), Object.values(top).map(part => part.element),
    h("div", { className: "pair" }, Object.values(rates).map(part => part.element)),
    h("h2", { style: "margin: 1.5rem 0 .3rem" }, "Past projects"),
    h("p", { className: "soft" }, "Client work, jobs, coursework and personal projects all count."), projects,
    h("div", { className: "actions" }, h("button", { type: "button", onclick: () => {
      if (projects.children.length < 20) projects.append(projectFields());
    } }, "Add a project")),
    h("div", { className: "gate" }, h("div", { className: "actions" }, action("Save profile", "pen", async () => {
      if (!projects.children.length) throw new Error("Add at least one project.");
      if (!form.reportValidity()) throw new Error("Fill in the marked field.");
      await storeProfile(read());
      location.hash = "#/jobs";
    }))));

  const cv = h("textarea", { id: "cv", maxLength: 10000 });
  const fromCv = h("details", { className: "panel", open: !saved && !suggested }, h("summary", {}, h("strong", {}, "Fill this in from my CV")),
    h("label", { className: "field", style: "margin-top: .8rem" }, "Paste your CV as text", cv),
    h("p", { className: "small soft" }, "Leave out your address and phone number. The text goes to Groq, which runs the AI model. GigBid saves nothing until you press Save."),
    h("div", { className: "actions" }, action("Read my CV", "pen", async () => {
      if (cv.value.trim().length < 100) throw new Error("Paste at least 100 characters.");
      const result = await api("/profile/from-cv", { method: "POST", body: { text: cv.value } });
      const { hourly_rate_usd, minimum_project_budget_usd } = read();
      await profilePage({ ...result.profile, hourly_rate_usd: hourly_rate_usd || "", minimum_project_budget_usd: minimum_project_budget_usd || "" }, result.warnings);
      view.scrollIntoView();
    })));

  const file = h("input", { type: "file", accept: "application/json,.json", hidden: true, "aria-label": "Profile file" });
  file.addEventListener("change", async () => {
    try {
      const chosen = file.files[0];
      if (!chosen || chosen.size > 200000) throw new Error();
      const restored = JSON.parse(await chosen.text());
      if (!Array.isArray(restored.projects) || !Array.isArray(restored.skills)) throw new Error();
      await profilePage(restored);
    } catch { file.after(h("span", { className: "danger small", role: "alert" }, "That is not a GigBid profile file.")); }
  });
  const manage = h("div", { className: "actions", style: "margin-top: 1rem" },
    saved && h("button", { type: "button", className: "link", onclick: () => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(saved, null, 2)], { type: "application/json" }));
      h("a", { href: url, download: "gigbid-profile.json" }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } }, "Download a copy"),
    h("button", { type: "button", className: "link", onclick: () => file.click() }, "Load a copy"), file,
    saved && action("Delete my profile", "link", async () => {
      if (!confirm("Delete your profile and projects? Proposals you already made keep the details they used.")) return;
      await api("/profile", { method: "DELETE" });
      backup.clear();
      await openSession();
      await profilePage();
    }));

  show(pageHead("My profile"), h("div", { className: "narrow" },
    h("p", { style: "margin-top: 1.2rem" }, "GigBid matches jobs to these projects and checks every letter against them. Other visitors cannot see your profile."),
    suggested && h("p", { className: "small" }, h("mark", {}, "Not saved yet. Check every line, then save.")),
    warnings.length > 0 && h("div", { className: "issues" }, h("strong", { className: "danger" }, "Check these numbers"), warnings.map(warning => h("div", {}, warning))),
    fromCv, form, manage));
}

async function storeProfile(profile) {
  const { profile: saved } = await api("/profile", { method: "PUT", body: profile });
  backup.write(saved);
  await openSession();
}

// --- Your data -------------------------------------------------------------------------------

async function privacyPage() {
  show(pageHead("Your data"), h("div", { className: "narrow", style: "padding-top: 1.2rem" },
    h("p", {}, "There is no account and no tracking. One cookie keeps your work apart from other visitors'."),
    h("ul", {},
      h("li", {}, "The server saves your profile, job posts, letters and style rules for up to 30 days. The free server can lose them sooner."),
      h("li", {}, "This browser keeps a copy of your profile, so it can be restored."),
      h("li", {}, "CV text, job posts and the parts of your profile a step needs go to Groq, which runs the AI models. Leave out anything you would not share with them."),
      h("li", {}, "The text of your CV is not saved here, only the profile you check and save.")),
    h("p", {}, "This is a student project, so please do not rely on it for anything confidential."),
    h("div", { className: "actions" }, action("Delete all my data", "", async () => {
      if (!confirm("Delete your profile, proposals and style rules from the server and this browser?")) return;
      await api("/session", { method: "DELETE" });
      backup.clear();
      await openSession();
      show(pageHead("Your data"), h("p", { className: "verdict" }, "Everything is deleted."));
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
    else if (page === "example" && ["proposal", "attack"].includes(id)) await runPage(null, id);
    else await ({ jobs: jobsPage, runs: runsPage, results: resultsPage, style: () => stylePage(), profile: () => profilePage(), privacy: privacyPage }[page] || jobsPage)();
  } catch (error) {
    show(problem(error.message));
  }
  view.focus({ preventScroll: true });
}

/** Load who this browser can bid as. */
async function openSession() {
  const session = await api("/session", { method: "POST" });
  freelancers = session.personas;
  const hasOwn = freelancers.some(person => person.persona_id === OWN);
  personaSelect.replaceChildren(...freelancers.map(person =>
    h("option", { value: person.persona_id }, `${person.display_name} (${person.persona_id === OWN ? "me" : "sample"})`)),
  ...(hasOwn ? [] : [h("option", { value: "new" }, "Me: add my profile")]));
  personaSelect.value = session.persona_id;
  return hasOwn;
}

async function start() {
  try {
    const hasOwn = await openSession();
    const copy = !hasOwn && backup.read();
    if (copy) await storeProfile(copy).catch(() => {}); // the server lost it, so put it back
    personaSelect.addEventListener("change", async () => {
      if (personaSelect.value === "new") {
        await openSession(); // nothing to bid with yet, so keep the current choice
        location.hash = "#/profile";
        return;
      }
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
