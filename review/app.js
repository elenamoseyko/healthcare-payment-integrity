"use strict";
const $ = (id) => document.getElementById(id);
const { cms, examples, provider, robustness } = JSON.parse(
  $("data").textContent,
);
const year = cms.test,
  order = ["rules", "xgboost", "isolation"],
  caps = Object.keys(year.methods.rules.budgets).map(Number);
const names = {
  rules: "Rules",
  xgboost: "XGBoost",
  isolation: "Isolation Forest",
  estimated_dollars: "Expected excess",
  volume: "Volume alone",
};
const colors = {
  rules: "#a2631b",
  xgboost: "#543757",
  isolation: "#16786e",
  volume: "#716779",
  estimated_dollars: "#355b96",
};
const schemes = {
  duplicate: "Duplicate billing",
  inflated: "Inflated payment",
  repeat: "Repeat service",
  unobservable: "Unobservable service",
  baseline: "No injected issue",
};
const types = {
  carrier: "Carrier",
  dme: "DME",
  inpatient: "Inpatient",
  outpatient: "Outpatient",
};
const features = {
  paid_usd: "Payment amount",
  peer_multiple: "Relative amount",
  matched_before: "Prior exact match",
  processing_lag: "Processing lag",
  days_since_match: "Recency",
  history_count: "Prior similar claims",
  provider_volume: "Provider volume",
  service_days: "Service duration",
  lines: "Line count",
  file_carrier: "Carrier indicator",
  file_outpatient: "Outpatient indicator",
  file_inpatient: "Inpatient indicator",
  file_dme: "DME indicator",
};
const num = (x) => x.toLocaleString("en-US");
const pct = (x) => (100 * x).toFixed(1) + "%";
const money = (c, precise = false) =>
  (c / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: precise ? 2 : 0,
    minimumFractionDigits: precise ? 2 : 0,
  });
const fmtShort = (v, currency) =>
  (v < 0 ? "−" : "") +
  (currency ? "$" : "") +
  Math.abs(v).toLocaleString("en-US", {
    notation: "compact",
    maximumFractionDigits: 2,
  });
const option = (value, label) => `<option value="${value}">${label}</option>`;
const dot = (m) => `<i class="dot" style="--color:${colors[m]}"></i>`;
const tag = (m) => `<span class="key">${dot(m)}${names[m]}</span>`;
const table = (cols, body) =>
  `<table><thead><tr>${cols.map((c) => `<th scope="col">${c}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table>`;
const td = (values) => values.map((s) => `<td>${s}</td>`).join("");
let method = "xgboost",
  k = 25,
  cost = 85,
  recovery = 0.35,
  page = 0,
  selected = null,
  queue = [];
const decisions = new Map();
const result = (m, n = k) => year.methods[m].budgets[n];
const net = (d) =>
  Math.round(d.captured_cents * recovery) - d.reviews * cost * 100;
const windows = examples.windows;
$("week").innerHTML = windows.map((w, i) => option(i, w.week)).join("");
$("rankMethod").innerHTML = order.map((m) => option(m, names[m])).join("");
$("legend").innerHTML = order.map(tag).join("");
$("capacity").max = caps.length - 1;
function changePage(id) {
  document.querySelectorAll("main>section").forEach((el) => {
    el.hidden = el.id !== id;
  });
  document
    .querySelectorAll("nav button")
    .forEach((el) => el.setAttribute("aria-pressed", el.dataset.page === id));
  if (id === "cases") setupQueue();
}
document
  .querySelectorAll("nav button")
  .forEach((el) => (el.onclick = () => changePage(el.dataset.page)));
$("openCases").onclick = () => {
  changePage("cases");
  $("cases").scrollIntoView({ block: "start" });
};
function renderChart() {
  const metric = $("measure").value;
  const value = (d) =>
    metric === "net"
      ? net(d) / 100
      : metric === "captured_cents"
        ? d.captured_cents / 100
        : d[metric];
  const label = (v) =>
    metric === "precision"
      ? Math.round(v * 100) + "%"
      : metric === "hits"
        ? num(Math.round(v))
        : fmtShort(v, true);
  const series = order.map((m) => caps.map((n) => value(result(m, n))));
  const bounds = series.flat();
  const unit = metric === "hits" ? 200 : 250000;
  const min = Math.floor(Math.min(0, ...bounds) / unit) * unit;
  const max =
    metric === "precision"
      ? 1
      : Math.ceil(Math.max(0, ...bounds) / unit) * unit;
  const span = max - min || unit;
  const x = (n) => 80 + ((n - 5) * 498) / 95,
    y = (v) => 207 - ((v - min) * 184) / span;
  let svg = `<svg viewBox="0 0 608 245" role="img" aria-label="${$("measure").selectedOptions[0].textContent} at different weekly capacities. Results for the selected point are in the comparison table.">`;
  for (let i = 0; i <= 4; i++) {
    const v = min + (span * i) / 4;
    svg += `<line x1="80" x2="579" y1="${y(v)}" y2="${y(v)}" stroke="#e7dedf"/><text x="69" y="${y(v) + 5}" text-anchor="end" fill="#655964" font-size="14">${label(v)}</text>`;
  }
  svg += `<line x1="${x(k)}" x2="${x(k)}" y1="10" y2="207" stroke="#9e9196" stroke-dasharray="4 4" />`;
  if (min < 0 && max > 0)
    svg += `<path d="M80 ${y(0)}H578" stroke="#877685" />`;
  order.forEach((m, i) => {
    svg += `<polyline points="${caps.map((n, j) => x(n) + "," + y(series[i][j])).join(" ")}" fill="none" stroke="${colors[m]}" stroke-width="${m === method ? 3.8 : 2.5}" stroke-linejoin="round" stroke-dasharray="${["6 3", "none", "2 3"][i]}"/>`;
    caps.forEach((n, j) => {
      svg += `<circle cx="${x(n)}" cy="${y(series[i][j])}" r="${n === k ? 5.5 : 2.7}" fill="${colors[m]}" stroke="white" stroke-width="1.25"/>`;
    });
  });
  caps.forEach((n, i) => {
    if ([5, 15, 25, 40, 60, 75, 100].includes(n))
      svg += `<text x="${x(n)}" y="232" fill="#655964" font-size="14" text-anchor="middle">${n}</text>`;
    const l = i ? (x(caps[i - 1]) + x(n)) / 2 : x(n) - 8,
      r = i === caps.length - 1 ? x(n) + 10 : (x(n) + x(caps[i + 1])) / 2;
    svg += `<rect fill="none" pointer-events="all" data-cap="${i}" x="${l}" y="6" width="${r - l}" height="232"><title>${n} reviews per week · ${order.map((m, j) => names[m] + " " + label(series[j][i])).join(" / ")}</title></rect>`;
  });
  $("chart").innerHTML = svg + "</svg>";
}
$("chart").onclick = (e) => {
  const p = e.target.closest("[data-cap]");
  if (p) {
    $("capacity").value = p.dataset.cap;
    update();
  }
};
function update() {
  k = caps[Number($("capacity").value)];
  cost = Number($("cost").value);
  recovery = Number($("recovery").value) / 100;
  $("capLabel").value = k;
  $("costLabel").value = "$" + cost;
  $("rateLabel").value = Math.round(recovery * 100) + "%";
  $("capacity").setAttribute("aria-valuetext", k + " claims per week");
  $("cost").setAttribute("aria-valuetext", "$" + cost);
  $("recovery").setAttribute("aria-valuetext", pct(recovery));
  const d = result(method);
  $("summary").innerHTML = [
    [
      names[method] + " · Issues found",
      num(d.hits),
      num(d.reviews) + " claims reviewed",
    ],
    [
      "Precision",
      pct(d.precision),
      num(d.false_positives) + " false positives",
    ],
    [
      "Excess identified",
      money(d.captured_cents),
      pct(d.excess_share) + " of simulated excess",
    ],
    [
      "Estimated net value",
      money(net(d)),
      money(d.reviews * cost * 100) + " review cost",
    ],
  ]
    .map(
      ([a, b, c]) =>
        `<div><span>${a}</span><b>${b}</b><small>${c}</small></div>`,
    )
    .join("");
  $("methodLabel").textContent = names[method] + " · Recall";
  $("schemes").innerHTML = Object.entries(year.by_scheme)
    .map(([name, total]) => {
      const hits = d.by_scheme[name];
      return `<div class="segment"><div class="row"><span>${schemes[name]}</span><b>${hits} / ${total}</b></div><div class="track"><i style="--color:${colors[method]};width:${(100 * hits) / total}%"></i></div></div>`;
    })
    .join("");
  $("population").textContent =
    `${num(year.claims)} claims · ${num(year.positives)} injected issues · ${num(d.reviews)} reviews per method. Select a method to inspect it above.`;
  $("comparison").innerHTML = table(
    [
      "Method",
      "Issues found",
      "False positives",
      "Precision",
      "Recall",
      "Excess identified",
      "Est. net value",
    ],
    order
      .map((m) => {
        const s = result(m);
        return `<tr class="${m === method ? "chosen" : ""}" data-method="${m}">${td([`<button aria-pressed="${m === method}">${tag(m)}</button>`, num(s.hits), num(s.false_positives), pct(s.precision), pct(s.recall), money(s.captured_cents), money(net(s))])}</tr>`;
      })
      .join(""),
  );
  const delta = result("xgboost").hits - result("rules").hits,
    diff = result("xgboost").captured_cents - result("rules").captured_cents;
  $("implication").innerHTML =
    `<b>At ${k} reviews per week</b>, XGBoost finds ${delta === 0 ? "as many issues as" : num(Math.abs(delta)) + (delta > 0 ? " more" : " fewer") + " issues than"} rules. It identifies ${money(Math.abs(diff))} ${diff >= 0 ? "more" : "less"} in simulated excess payments. ${net(d) < 0 ? "Under these assumptions the selected queue costs more to review than it returns." : ""}`;
  renderChart();
}
$("comparison").onclick = (e) => {
  const r = e.target.closest("[data-method]");
  if (r) {
    method = r.dataset.method;
    update();
    $("comparison")
      .querySelector(".chosen button")
      .focus({ preventScroll: true });
  }
};
for (const id of ["capacity", "cost", "recovery"]) $(id).oninput = update;
$("measure").onchange = renderChart;
$("reset").onclick = () => {
  method = "xgboost";
  $("capacity").value = caps.indexOf(25);
  $("cost").value = 85;
  $("recovery").value = 35;
  $("measure").value = "hits";
  update();
};
$("export").onclick = () => {
  const rows = [
    [
      "simulation_year",
      "seed",
      "reviews_per_week",
      "cost_per_review_usd",
      "assumed_recovery_fraction",
      "method",
      "reviews",
      "issues_found",
      "false_positives",
      "precision",
      "recall",
      "simulated_excess_identified_usd",
      "estimated_net_usd",
    ],
  ];
  for (const m of order) {
    const s = result(m);
    rows.push([
      2022,
      cms.seed,
      k,
      cost,
      recovery,
      names[m],
      s.reviews,
      s.hits,
      s.false_positives,
      s.precision,
      s.recall,
      (s.captured_cents / 100).toFixed(2),
      (net(s) / 100).toFixed(2),
    ]);
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([rows.map((r) => r.join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  a.download = `simulated-claims-${k}-per-week.csv`;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
};
function setupQueue() {
  $("rankMethod").value = method;
  const window = windows[+$("week").value],
    mi = order.indexOf(method);
  queue = window.cases
    .filter((c) => c.ranks[mi] <= k)
    .sort((a, b) => a.ranks[mi] - b.ranks[mi]);
  page = 0;
  selected = queue[0];
  $("caseContext").textContent =
    `Top ${k} claims by ${names[method]} for the week of ${window.week}. Change review capacity in Claims simulation. Your decisions stay in memory until reload.`;
  drawQueue();
}
function drawQueue() {
  $("list").innerHTML = queue
    .slice(page * 7, page * 7 + 7)
    .map(
      (c) =>
        `<button data-case="${c.id}" aria-pressed="${selected === c}"><span>#${c.ranks[order.indexOf(method)]}</span><b>${c.id}</b><span>${types[c.kind]}</span><span>${money(c.paid)}</span></button>`,
    )
    .join("");
  $("prev").disabled = page === 0;
  $("next").disabled = (page + 1) * 7 >= queue.length;
  $("progress").textContent = `${page + 1} / ${Math.ceil(queue.length / 7)}`;
  showEvidence();
}
function showEvidence() {
  const c = selected,
    prior =
      c.prior === 0
        ? "None"
        : c.days >= 366
          ? "366+ days ago"
          : c.days + " days ago";
  const facts = [
    ["Payment", money(c.paid, true)],
    ["Vs. historical median", c.multiple.toFixed(2) + "×"],
    ["Previous exact match", c.matched ? "Yes" : "No"],
    ["Last similar claim", prior],
    ["Processing lag", c.lag + " days"],
    ["Service lines", num(c.lines)],
  ];
  $("detail").innerHTML =
    `<div class="eyebrow">${types[c.kind]} · ${c.id}</div><h3>Would you investigate?</h3>
 <div class="metrics">${facts.map(([a, b]) => `<div><span class="tiny">${a}</span><b>${b}</b></div>`).join("")}</div>
 <p>${order.map((m, i) => names[m] + " #" + c.ranks[i]).join(" &nbsp;·&nbsp; ")}</p>
 <p><b>XGBoost evidence</b><br>${c.drivers.map(([key, value]) => features[key] + " +" + value.toFixed(2)).join(" · ") || "No positive contributors"}</p>
 <p class="tiny">Largest upward TreeSHAP contributions to the raw model score. An exact match includes dates, amount, provider, beneficiary, service group and line count. These signals require investigation.</p>
 <div class="actions"><button class="solid" data-choice="Investigate">Investigate</button><button class="quiet" data-choice="Pass">Pass</button><button class="quiet" data-choice="Reveal">Reveal</button></div><div id="decision" role="status"></div>`;
  displayDecision();
}
function displayDecision() {
  const action = decisions.get(selected.id);
  $("decision").innerHTML = action
    ? `<p><b>${action === "Reveal" ? "Answer key" : "You chose " + action.toLowerCase()} · ${schemes[selected.outcome]}</b><br>Simulated excess of ${money(selected.excess, true)}. ${selected.outcome === "baseline" ? "The simulator left this record unchanged." : selected.outcome === "inflated" ? "Only the added amount counts as excess." : "The full simulated payment counts as excess."}</p>`
    : "";
}
$("detail").onclick = (e) => {
  const b = e.target.closest("[data-choice]");
  if (b) {
    decisions.set(selected.id, b.dataset.choice);
    displayDecision();
  }
};
$("list").onclick = (e) => {
  const b = e.target.closest("[data-case]");
  if (b) {
    selected = queue.find((c) => c.id === b.dataset.case);
    drawQueue();
    $("list")
      .querySelector('[aria-pressed="true"]')
      .focus({ preventScroll: true });
  }
};
$("prev").onclick = () => {
  page--;
  selected = queue[page * 7];
  drawQueue();
};
$("next").onclick = () => {
  page++;
  selected = queue[page * 7];
  drawQueue();
};
$("week").onchange = setupQueue;
$("rankMethod").onchange = () => {
  method = $("rankMethod").value;
  update();
  setupQueue();
};
function benchmark() {
  const p = provider.test,
    a = provider.audit;
  $("providerStudy").innerHTML =
    `<div class="eyebrow">Separate study · Kaggle</div><h2>Which providers would you review?</h2>
 <p class="sub">The training files contain ${num(a.claims)} claims from ${num(a.providers)} providers. In the held-out group, ${p.flagged} of ${num(p.providers)} providers carried a potential fraud flag. Each method selects 100.</p>
 <div class="scroll">${table(
   ["Ranking", "Flags in top 100", "Precision", "Recall", "Average precision"],
   ["xgboost", "isolation", "volume", "rules"]
     .map((m) => {
       const s = p.methods[m];
       return `<tr>${td([tag(m), s.hits, pct(s.precision), pct(s.recall), s.ap.toFixed(3)])}</tr>`;
     })
     .join(""),
 )}</div>
 <p class="callout">XGBoost selects ${p.methods.xgboost.hits - p.methods.volume.hits} more flagged providers than ranking solely by claim volume. A potential fraud flag is a screening label. It cannot establish fraud by a provider or on an individual claim.</p>
 <p class="sub">Each provider appears in one split only. This measures cross-sectional ranking using provider aggregates. The groups may share beneficiaries and physicians. No Kaggle labels enter the Medicare simulation.</p>`;
  const f = robustness.forward;
  $("forward").innerHTML =
    `<div class="eyebrow">Exploratory follow-up · ${f.start} to ${f.end}</div><h2>When the objective changes</h2>
 <p class="sub">In ${f.weeks} later processing weeks, ${num(f.claims)} claims included ${f.positives} simulated issues. Each method received 25 slots per week. The fourth method predicts the excess fraction and multiplies it by the payment amount.</p>
 <div class="scroll">${table(
   [
     "Method",
     "Issues found",
     "Precision",
     "Excess identified",
     "Share of excess",
   ],
   [...order, "estimated_dollars"]
     .map((m) => {
       const s = f.methods[m];
       return `<tr>${td([tag(m), s.hits, pct(s.precision), money(s.captured_cents), pct(s.excess_share)])}</tr>`;
     })
     .join(""),
 )}</div>
 <p class="callout">Ranking by expected dollars captures more simulated excess and finds fewer issues than classification. This short follow-up tests a hypothesis formed after reviewing the 2022 results. Real-world performance remains unknown.</p>`;
  const largest = windows
    .flatMap((w) => w.cases)
    .find((c) => c.id === examples.largest_case);
  $("replicates").innerHTML =
    `<div class="eyebrow">2022 · 25 reviews per week</div><h2>Does the result repeat?</h2>
 <p class="sub">Each run changes the injected cases, fitting seed and tie order. The source data and weekly review budget stay fixed.</p>
 <div class="scroll">${table(
   ["Seed", ...order.map((m) => names[m] + " · issues / excess")],
   Object.entries(robustness.replicates)
     .map(
       ([seed, run]) =>
         `<tr>${td([seed, ...order.map((m) => run[m].hits + " / " + money(run[m].captured_cents))])}</tr>`,
     )
     .join(""),
 )}</div>
 <p class="callout">In the original run, claim ${largest.id} had ${money(largest.excess)} of simulated excess. Rules ranked it #${largest.ranks[0]} and XGBoost ranked it #${largest.ranks[1]}. A single large case can change which method identifies the most dollars.</p><button id="trace" class="solid">Inspect this case →</button>`;
  $("trace").onclick = () => {
    const wi = windows.findIndex((w) => w.cases.includes(largest));
    $("week").value = wi;
    method = order[0];
    $("capacity").value = caps.indexOf(25);
    update();
    changePage("cases");
    selected = largest;
    page = Math.max(0, Math.floor(queue.indexOf(largest) / 7));
    drawQueue();
    $("detail").scrollIntoView({ block: "nearest" });
  };
  $("design").innerHTML =
    `<div class="eyebrow">Study design</div><h2>What the data supports</h2>
 <p class="sub">CMS synthetic Medicare payments were collapsed to one record per claim. The study uses 2015–16 as a price reference, 2017–20 for training, 2021 for validation and 2022 for testing. Histories use earlier processing weeks only. Duplicate and repeat copies stay with their source partition.</p>
 <p class="sub">The simulator assigns roughly ${pct(cms.rate)} of records a payment issue. Original CMS claims have no verified fraud outcome. Precision is the share of reviews with an injected issue. Recall is the share of injected issues found. All cases here use artificial identifiers. This report cannot validate savings or authorize a payment decision.</p>`;
}
// Only accept the public portfolio's supported capacities and chart measures.
function loadPreview() {
  const params = new URLSearchParams(window.location.search);
  const chosen = caps.indexOf(Number(params.get("reviews")));
  if (chosen >= 0) $("capacity").value = chosen;
  const mode = params.get("measure");
  if (["hits", "captured_cents"].includes(mode)) $("measure").value = mode;
}
benchmark();
loadPreview();
update();
