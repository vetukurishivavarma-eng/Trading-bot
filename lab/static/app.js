"use strict";
const $ = id => document.getElementById(id);
// All feed text goes through textContent: headlines are untrusted.
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k === "style" ? e.style.cssText = v : e[k] = v;
  e.append(...kids.flat(Infinity).filter(x => x !== null && x !== undefined));
  return e;
}
const svg = (tag, attrs, text) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text) e.textContent = text;
  return e;
};
let dp = 0;  // paise matter only on small accounts
const inr = (x, d = dp) => (x < 0 ? "-" : "") + "₹" + Math.abs(x).toLocaleString("en-IN", {minimumFractionDigits: d, maximumFractionDigits: d});
const pc = (x, d = 2) => x === null || x === undefined ? "n/a" : (x * 100).toFixed(d) + "%";
const sign = x => x > 0 ? "up" : x < 0 ? "down" : "";
const when = t => new Date(typeof t === "number" ? t * 1000 : t).toLocaleString("en-IN", {timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false});
const NAMES = {rules_news_only: "Rules, news only", rules_plus_market: "Rules + market gate", random_entry: "Random entry", buy_and_hold: "Buy and hold", no_trade: "No trade", rules: "Rules", ai: "Hosted AI"};
const nm = k => NAMES[k] || (k.startsWith("ai_") ? "AI: " + k.slice(3) : k);
const COLORS = {rules_news_only: "--s1", rules: "--s1", rules_plus_market: "--s2", random_entry: "--s3", buy_and_hold: "--s4"};
const color = k => `var(${COLORS[k] || "--s5"})`;
const WORLDS = {planted: "Replay: synthetic, planted news effect", null: "Replay: synthetic, no news effect", historical: "Replay: your historical data", forward: "Forward test: your data"};
const DAILY = "https://raw.githubusercontent.com/vetukurishivavarma-eng/Trading-bot/results/days.json";
let results = null, state = null, lastKey = "", daily = [];

function options(sel, pairs) {
  const sig = JSON.stringify(pairs), old = sel.value;
  if (sel.dataset.sig === sig) return;
  sel.dataset.sig = sig;
  sel.replaceChildren(...pairs.map(([v, t]) => h("option", {value: v}, t)));
  if (pairs.some(p => p[0] === old)) sel.value = old;
}
// All paper-trading days as one run: every day starts with a fresh INR 2,000, so the total adds up the daily results.
function dailyRun(k) {
  const start = 2000, days = daily.filter(d => d[k]), at = (d, t) => Date.parse(`${d.day}T${t}:00+05:30`) / 1000;
  let eq = start, peak = start, dd = 0;
  const curve = days.length ? [[at(days[0], "09:15"), start]] : [];
  for (const d of days) { eq += d[k].net; peak = Math.max(peak, eq); dd = Math.max(dd, 1 - eq / peak); curve.push([at(d, "15:30"), eq]); }
  const trades = days.flatMap(d => d[k].trades), realized = trades.reduce((a, t) => a + t.net, 0), positions = days.at(-1)?.[k].still_open || [];
  return {start_cash: start, equity: eq, cash: eq, realized, unrealized: Math.round((eq - start - realized) * 100) / 100 || 0, positions, max_drawdown: dd, drawdown: 1 - eq / peak,
    killed: null, curve, trades, decisions: days.flatMap(d => d.signals.filter(s => s.engine.startsWith("ai") === (k === "ai")))};
}
const real = () => !!state?.demo?.feed.startsWith("historical");
function runs() {
  const s = $("source").value;
  if (s === "daily") return {ai: dailyRun("ai"), rules: dailyRun("rules")};
  if (s === "monitor" || s === "demo") {
    const p = state && state[s];
    return p ? {...(p.ai_run ? {ai: p.ai_run} : {}), rules: p.run} : {};
  }
  return results?.worlds[s]?.runs || {};
}
function draw() {
  const worlds = Object.keys(results?.worlds || {}).map(k => [k, WORLDS[k] || k]);
  const demo = state?.demo ? [["demo", real() ? `Real session ${state.demo.feed.slice(11)}, live pipeline` : "Synthetic day, live pipeline"]] : [];
  // The first option is the default view: a real session beats synthetic data.
  const day = [["daily", `Daily results, paper trading${daily.length ? "" : " (none yet)"}`]];
  options($("source"), [...(daily.length ? day : []), ...(real() ? [...demo, ...worlds] : [...worlds, ...demo]), ["monitor", "Live news monitor"], ...(daily.length ? [] : day)]);
  const all = runs();
  options($("strategy"), Object.keys(all).map(k => [k, nm(k)]));
  const src = $("source").value, strat = $("strategy").value, run = all[strat];
  health(src);
  const live = src === "monitor";
  $("export").disabled = src === "daily";
  $("feedlabel").textContent = src === "daily" ? "Real news and Yahoo prices, one result per trading day. Spread is assumed." : live ? (state?.prices ? "LIVE: real news and Yahoo prices, polled. Spread is assumed." : "News: LIVE official RSS, polled. Prices: UNAVAILABLE, so no fills.") :
    src === "demo" && real() ? `Data: REAL news and prices of ${state.demo.feed.slice(11)}, played back fast. News delay and spread are assumed.` :
    ["historical", "forward"].includes(src) ? "Data: HISTORICAL, supplied by you" : "Data: SYNTHETIC. Fictional companies and prices.";
  if (!run) return;
  dp = run.start_cash < 1e5 ? 2 : 0;
  const key = JSON.stringify([src, strat, $("filter").value, run.equity, run.killed, run.curve.length, run.decisions.length, run.decisions.at(-1)?.id, results?.generated, daily.length, daily.at(-1)?.day]);
  if (key === lastKey) return;
  lastKey = key;
  const pnl = run.equity - run.start_cash;
  const kp = (label, val, cls = "", note = "") => h("div", {}, h("small", {className: "dim"}, label), h("b", {className: cls}, val), note ? h("small", {className: "dim"}, note) : null);
  $("kpis").replaceChildren(
    kp("Simulated equity", inr(run.equity), "", `${pnl >= 0 ? "+" : ""}${pc(pnl / run.start_cash)} from ${inr(run.start_cash)}`),
    kp("Cash", inr(run.cash)), kp("Realized P&L", inr(run.realized), sign(run.realized), "after fees"),
    kp("Unrealized P&L", inr(run.unrealized), sign(run.unrealized), `${run.positions.length} open`),
    kp("Max drawdown", pc(run.max_drawdown), "", `now ${pc(run.drawdown)}`),
    kp("Entries", run.killed ? "Halted" : "Allowed", run.killed ? "down" : "", run.killed || "within limits"));
  chart(all, strat, live);
  news(run);
  trades(run);
  board(src, strat);
}

function chart(all, strat, live) {
  const box = $("chart"), names = Object.keys(all).filter(k => all[k].curve.length > 1);
  $("legend").replaceChildren(...names.map(k => h("span", {}, h("i", {className: "key", style: `background:${color(k)}`}), nm(k))));
  $("curvetable").replaceChildren();
  if (!names.length) {
    box.replaceChildren(h("p", {className: "dim"}, $("source").value === "daily" ? "No trading day yet. Results appear here by about 16:00 on each trading day, starting 28 December 2026." : live && state?.prices ? "Waiting for the market: prices arrive 09:15 to 15:30 on trading days." : live ? "No equity curve: there is no authorized free price feed, so the monitor records decisions but cannot fill orders." : "No price data yet."));
    return;
  }
  const ts = [...new Set(names.flatMap(k => all[k].curve.map(p => p[0])))].sort((a, b) => a - b);
  const series = Object.fromEntries(names.map(k => {
    let i = 0, v = all[k].start_cash;
    return [k, ts.map(t => { while (i < all[k].curve.length && all[k].curve[i][0] <= t) v = all[k].curve[i++][1]; return v; })];
  }));
  const vals = Object.values(series).flat(), W = Math.max(300, box.clientWidth), H = 270, L = 74, R = 10, T = 10, B = 26;
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo || 100) * 0.08; lo -= pad; hi += pad;
  const x = i => L + i / Math.max(1, ts.length - 1) * (W - L - R), y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  const s = svg("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Simulated equity over trading time for each strategy"});
  for (let i = 0; i <= 4; i++) {
    const v = lo + (hi - lo) * i / 4;
    s.append(svg("line", {x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)"}),
      svg("text", {x: L - 8, y: y(v) + 4, "text-anchor": "end", fill: "var(--ink2)", "font-size": 12}, inr(v)));
  }
  const day = t => new Date(t * 1000).toLocaleDateString("en-IN", {timeZone: "Asia/Kolkata", day: "numeric", month: "short"});
  const oneDay = day(ts[0]) === day(ts.at(-1));
  const lab = t => oneDay ? new Date(t * 1000).toLocaleTimeString("en-IN", {timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false}) : day(t);
  for (const f of [0, .5, 1]) {
    const i = Math.round(f * (ts.length - 1));
    s.append(svg("text", {x: x(i), y: H - 6, "text-anchor": f === 0 ? "start" : f === 1 ? "end" : "middle", fill: "var(--ink2)", "font-size": 12}, lab(ts[i])));
  }
  for (const k of [...names.filter(n => n !== strat), strat].filter(n => series[n]))
    s.append(svg("path", {d: "M" + series[k].map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("L"), fill: "none",
      stroke: color(k), "stroke-width": k === strat ? 2.5 : 1.5, opacity: k === strat ? 1 : .65, "stroke-linejoin": "round"}));
  const hair = svg("line", {y1: T, y2: H - B, stroke: "var(--ink2)", visibility: "hidden"});
  s.append(hair);
  const tip = h("div", {id: "tip", hidden: true});
  s.onpointermove = e => {
    const r = s.getBoundingClientRect(), i = Math.max(0, Math.min(ts.length - 1, Math.round(((e.clientX - r.left) / r.width * W - L) / (W - L - R) * (ts.length - 1))));
    hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i)); hair.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.replaceChildren(h("div", {className: "dim"}, when(ts[i])), ...names.map(k => h("div", {}, h("i", {className: "key", style: `background:${color(k)}`}), h("b", {}, inr(series[k][i])), " " + nm(k))));
    const px = x(i) / W * r.width;
    tip.style.left = (px > r.width / 2 ? px - tip.offsetWidth - 12 : px + 12) + "px"; tip.style.top = "14px";
  };
  s.onpointerleave = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); };
  box.replaceChildren(s, tip);
  const last = {};
  ts.forEach((t, i) => last[day(t)] = i);
  $("curvetable").replaceChildren(table(["Date", ...names.map(nm)], Object.entries(last).map(([d, i]) => [d, ...names.map(k => inr(series[k][i]))]), 1));
}

function table(head, rows, numFrom, sel) {
  return h("table", {}, h("thead", {}, h("tr", {}, head.map((t, i) => h("th", {className: i >= numFrom ? "n" : "", scope: "col"}, t)))),
    h("tbody", {}, rows.map((r, j) => h("tr", {className: sel === j ? "sel" : ""}, r.map((c, i) => h("td", {className: i >= numFrom ? "n" : ""}, c instanceof Node ? c : String(c ?? "n/a")))))));
}

function news(run) {
  const f = $("filter").value, acted = ["entry ordered", "exit ordered", "entry cancelled"], drop = ["duplicate", "stale", "bad_timestamp", "backlog"];
  const kind = o => acted.includes(o) ? "acted" : drop.includes(o) ? "dropped" : "abstain";
  const items = run.decisions.filter(d => f === "all" || kind(d.outcome) === f).slice(-150).reverse();
  $("news").replaceChildren(...(items.length ? items.map(d => h("li", {},
    h("p", {className: "head"}, d.link && d.link.startsWith("https://") ? h("a", {href: d.link, target: "_blank", rel: "noopener noreferrer"}, d.headline) : d.headline),
    h("p", {className: "small"}, h("b", {className: kind(d.outcome) === "acted" ? (d.direction > 0 ? "up" : "down") : "dim"}, d.outcome.replaceAll("_", " ")),
      d.engine ? `: ${d.reason}${d.evidence ? `, evidence “${d.evidence}”` : ""}${d.direction ? `, confidence ${d.confidence}` : ""}` : ""),
    h("p", {className: "small dim"}, `${d.source}. Published ${d.published ? (d.precision === "day" ? when(d.published).slice(0, 6) + ", time not given" : when(d.published)) : "unknown"}, received ${when(d.received)}${d.engine ? `. Decided by ${d.engine}` : ""}`)
  )) : [h("li", {className: "dim"}, "Nothing here with this filter.")]));
}

function trades(run) {
  $("trades").replaceChildren(run.trades.length ? table(["Symbol", "Exit reason", "Bought", "Qty", "Entry", "Exit", "Fees", "Net P&L"],
    [...run.trades].reverse().slice(0, 300).map(t => [t.symbol, t.reason, when(t.entry_ts), t.qty, t.entry.toFixed(2), t.exit.toFixed(2), inr(t.fees, 2), h("span", {className: sign(t.net)}, inr(t.net, 2))]), 3)
    : h("p", {className: "dim"}, "No completed simulated trades."));
}

function board(src, strat) {
  if (src === "daily") {
    const cell = x => x ? h("span", {className: sign(x.net)}, inr(x.net, 2)) : "off", sum = k => daily.reduce((a, d) => a + (d[k]?.net || 0), 0);
    $("compare").hidden = !daily.length;
    $("boardtitle").textContent = "Profit and loss by day";
    $("board").replaceChildren(table(["Day", "Hosted AI", "AI trades", "Rules", "Rules trades", "Median news delay"], [
      [`Total, ${daily.length} day${daily.length === 1 ? "" : "s"}`, cell({net: sum("ai")}), daily.reduce((a, d) => a + (d.ai?.trades.length || 0), 0), cell({net: sum("rules")}), daily.reduce((a, d) => a + d.rules.trades.length, 0), ""],
      ...[...daily].reverse().map(d => [new Date(d.day + "T12:00:00+05:30").toLocaleDateString("en-IN", {timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", year: "numeric"}),
        cell(d.ai), d.ai ? d.ai.trades.length : "off", cell(d.rules), d.rules.trades.length, d.news_delay_min ? `${d.news_delay_min.median} min` : "n/a"])], 1, 0));
    $("boardnote").textContent = "After simulated charges. Each day starts with a fresh ₹2,000 for each strategy; the figures at the top add the days together.";
    return;
  }
  $("boardtitle").textContent = "Strategy comparison, out-of-sample";
  const w = results?.worlds[src];
  $("compare").hidden = !w;
  if (!w) return;
  $("board").replaceChildren(table(["Strategy", "Net return", "Max drawdown", "Trades", "Precision", "Coverage", "Mean trade", "95% range", "Fees", "Model cost"],
    w.leaderboard.map(b => [h("span", {}, h("i", {className: "key", style: `background:${b.name === "no_trade" ? "var(--ink2)" : color(b.name)}`}), nm(b.name)),
      h("span", {className: sign(b.net_return)}, pc(b.net_return)), pc(b.max_drawdown), b.trades, pc(b.precision, 0), pc(b.coverage, 0),
      b.mean_trade === null ? "n/a" : inr(b.mean_trade), b.mean_trade_ci95 ? `${inr(b.mean_trade_ci95[0])} to ${inr(b.mean_trade_ci95[1])}` : "n/a", inr(b.fees), inr(b.model_cost_inr)]), 1,
    w.leaderboard.findIndex(b => b.name === strat)));
  const t = w.splits.test, note = {planted: "Positive control: the headlines were built to move these prices, so a profit only shows the software works.", null: "Negative control: headlines have no effect here, so trading should lose roughly its costs."}[src] || "Your data. A small sample proves little.";
  $("boardnote").textContent = `${note} Test period ${t[0]} to ${t[1]} (${t[2]} trading days), parameters ${w.params_hash} fixed beforehand. AI: ${w.ai.status}`;
}

function health(src) {
  if (!state) return;
  const p = src === "demo" && state.demo ? state.demo : state.monitor, l = p.latency_ms, a = state.ai, c = p.counts;
  const row = (k, v) => [h("dt", {}, k), h("dd", {}, v)];
  const ms = o => o.n ? [o.p50.toFixed(2), o.p95.toFixed(2), o.p99.toFixed(2), o.n] : ["n/a", "n/a", "n/a", 0];
  const sl = p.source_latency_ms;
  const y = state.prices;
  $("health").replaceChildren(
    h("p", {className: "small dim"}, `Internal pipeline time in ms, ${src === "demo" ? (real() ? "real session" : "synthetic day") : "live monitor"}`),
    table(["Stage", "p50", "p95", "p99", "n"], [["Queue wait", ...ms(l.queue)], ["Parse", ...ms(l.parse)], ["Decide", ...ms(l.decide)], ["Order", ...ms(l.order)], ["Total", ...ms(l.total)]], 1),
    h("h3", {}, "Service"), h("dl", {},
      row("Publish to receive, p50", sl.n ? (sl.p50 / 1000).toFixed(1) + " s" : "no timed items yet"),
      row("Queue depth, now / peak", `${p.queue_depth} / ${p.max_queue_depth}`),
      row("Dropped news / quotes", `${c.dropped_news || 0} / ${c.dropped_quotes || 0}`),
      row("Stale / duplicate / backlog", `${c.stale || 0} / ${c.duplicate || 0} / ${c.backlog || 0}`),
      row("Memory / CPU", `${state.health.rss_mb} MB / ${state.health.cpu_percent}%`)),
    h("h3", {}, "News feeds"), h("dl", {}, state.feeds.length ? state.feeds.map(f => row(f.name, h("span", {className: f.error ? "down" : ""}, f.error ? `Failing: ${f.error}` : f.last_ok ? `OK ${when(f.last_ok)}, every ${Math.round(f.interval_s / 60)} min` : "Waiting for first poll"))) : row("Feeds", "Switched off")),
    y ? h("dl", {}, row("Yahoo prices", h("span", {className: y.error ? "down" : ""}, y.error ? `Failing: ${y.error}` : y.last_ok ? `OK ${when(y.last_ok)}, ${y.delay_s ?? "?"} s behind` : "Waiting for market hours"))) : null,
    h("h3", {}, "Hosted AI"), h("dl", {}, a.enabled ? [row("Calls today / answered", `${a.used_today} / ${a.ok}`), row("Tokens", a.tokens), row("Quota errors / timeouts / invalid", `${a.quota_errors} / ${a.timeouts} / ${a.invalid}`), row("Provider requests left", a.remaining_requests ?? "unknown")] : row("Status", "Not configured, no AI decisions are made")));
}

function say(t) { $("msg").textContent = t; }
async function post(path) {
  const r = await fetch(path, {method: "POST", headers: {"X-Lab-Token": $("token").value || "local"}});
  if (!r.ok) { say((await r.json().catch(() => ({}))).detail || `Request failed (${r.status})`); return false; }
  say(""); return true;
}
async function refresh() {
  try {
    const was = state?.replay;
    state = await (await fetch("/api/state")).json();
    $("uptime").textContent = `Up ${Math.floor(state.uptime_s / 3600)}h ${Math.floor(state.uptime_s / 60) % 60}m since last start`;
    $("tokenbox").hidden = state.controls !== "token";
    const locked = state.controls === "locked", halted = state.monitor.run.killed;
    $("session").hidden = !state.session;
    $("session").disabled = $("demo").disabled = $("kill").disabled = locked;
    $("replay").disabled = state.hosted || state.replay === "running";
    $("replay").textContent = state.replay === "running" ? "Replay running" : "Run replay";
    $("kill").textContent = halted ? "Resume entries" : "Kill switch";
    if (was === "running" && state.replay === "idle") { say(state.replay_error || "Replay finished."); await load(); }
    if ($("msg").dataset.offline) { say(""); delete $("msg").dataset.offline; }
  } catch { say("Cannot reach the server. Showing the last data received."); $("msg").dataset.offline = 1; }
  draw();
}
async function load() {
  const r = await fetch("/api/results");
  results = r.ok ? await r.json() : null;
  if (!r.ok) say((await r.json()).detail);
}
async function loadDaily() {
  try {
    const r = await fetch(DAILY);
    if (r.ok) daily = await r.json();  // 404 until the first trading day is published
  } catch { /* GitHub unreachable: keep what we have */ }
}
$("source").onchange = $("strategy").onchange = $("filter").onchange = draw;
$("kill").onclick = async () => { if (await post(state.monitor.run.killed ? "/api/resume" : "/api/kill")) refresh(); };
for (const b of ["demo", "session"])
  $(b).onclick = async () => { if (await post("/api/" + b)) { await refresh(); $("source").value = "demo"; draw(); } };
$("replay").onclick = async () => { if (await post("/api/replay")) refresh(); };
$("export").onchange = e => {
  if (e.target.value) location.href = `/api/export/${$("source").value}/${encodeURIComponent($("strategy").value)}/${e.target.value}`;
  e.target.value = "";
};
addEventListener("resize", () => { lastKey = ""; draw(); });
(async () => { await Promise.all([load(), loadDaily()]); setInterval(loadDaily, 600000); await refresh(); setInterval(refresh, 2000); })();
