"use strict";
// ST DevBench debugger page: everything goes through /api/debug/*.
const $ = (id) => document.getElementById(id);
let view = null, sel = null, curFile = null, srcCache = {}, bpLines = {};

async function api(method, path, body) {
  const r = await fetch("/api/debug/" + path, method === "GET" ? {} : { method, body: JSON.stringify(body || {}) });
  const j = await r.json().catch(() => ({ ok: false, error: "bad response" }));
  if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
  return j;
}
const say = (m) => { $("msg").textContent = m || ""; };
const h8 = (n) => n.toString(16).padStart(8, "0");
const h6 = (n) => n.toString(16).padStart(6, "0");
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

async function act(method, path, body) {
  say("");
  try { show(await api(method, path, body)); } catch (e) { say(e.message); }
}

let timer = null;
function show(v) {
  view = v;
  clearTimeout(timer);
  if (v.state === "running") timer = setTimeout(async () => { try { show(await api("GET", "state")); } catch (e) { say(e.message); } }, 400);
  const st = $("state");
  st.textContent = v.state === "stopped" ? "stopped" + (v.stop && v.stop.reason ? " (" + (v.stop.kind || v.stop.reason) + ")" : "") : v.state;
  st.className = "state " + v.state;
  if (v.note) say(v.note);
  const stopped = v.state === "stopped";
  for (const id of ["into", "over", "out", "line", "runto", "reverse", "resume"]) $("btn-" + id).disabled = !stopped;
  $("btn-pause").disabled = stopped;
  renderBps(v); renderWps(v);
  if (!stopped) return;
  $("where").textContent = v.where.function ? v.where.function + (v.where.line ? "  " + v.where.file + ":" + v.where.line : "") : "";
  renderRegs(v); renderStack(v); renderWatches(v); renderDisasm(v);
  renderSource(v);
}

function renderRegs(v) {
  const box = $("regs"); box.textContent = "";
  for (const k of ["d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "pc", "sr", "usp"]) {
    const d = el("div", "reg" + (v.changed.includes(k) ? " changed" : ""));
    d.dataset.reg = k;
    d.append(el("span", "n", k + " "), el("span", "v", k === "sr" ? v.regs[k].toString(16).padStart(4, "0") : h8(v.regs[k])));
    box.append(d);
  }
  $("flags").textContent = "flags " + ["x", "n", "z", "v", "c"].map((f) => (v.flags[f] ? f.toUpperCase() : f)).join(" ");
}

function renderStack(v) {
  const ol = $("callstack"); ol.textContent = "";
  for (const f of v.callstack) {
    const li = el("li", f.confidence === "guess" ? "guess" : "", (f.function || "?") + (f.line ? "  " + f.file + ":" + f.line : "  $" + h6(f.pc)) +
      (f.confidence === "guess" ? "  (guess)" : ""));
    li.dataset.pc = f.pc; li.title = "return address $" + h6(f.pc) + ", found by " + f.how;
    li.onclick = () => f.file && openFile(f.file, f.line);
    ol.append(li);
  }
  $("stackhow").textContent = "(a6 chain, then verified return addresses: best effort)";
}

function renderWatches(v) {
  const box = $("watches"); box.textContent = "";
  for (const w of v.watches) {
    const d = el("div", "item"); d.dataset.expr = w.expr;
    d.append(el("span", "", w.expr + " = "),
      w.error ? el("span", "err", w.error) : el("span", w.changed ? "changed" : "", w.value + " (" + w.hex + ")"));
    const x = el("span", "x", "✕"); x.onclick = () => act("DELETE", "exprs?id=" + w.id).then(() => api("GET", "state").then(show));
    d.append(x); box.append(d);
  }
}

function renderBps(v) {
  bpLines = {};
  const box = $("bps"); box.textContent = "";
  for (const b of v.breakpoints) {
    if (b.file && b.line) bpLines[b.file.split("/").pop() + ":" + b.line] = b.id;
    const d = el("div", "item"); d.dataset.id = b.id;
    d.append(el("span", "", "#" + b.id + " " + b.label + (b.cond ? "  if " + b.cond : "") + (b.host_only ? " (host)" : "") + "  hits " + b.hits));
    const x = el("span", "x", "✕"); x.onclick = async () => { try { await api("DELETE", "breakpoints?id=" + b.id); show(await api("GET", "state")); } catch (e) { say(e.message); } };
    d.append(x); box.append(d);
  }
}

function renderWps(v) {
  const box = $("wps"); box.textContent = "";
  for (const w of v.watchpoints) {
    const d = el("div", "item"); d.dataset.id = w.id;
    d.append(el("span", "", "#" + w.id + " $" + w.addr.slice(2) + " " + w.size + "B " + w.mode + (w.cond ? " if " + w.cond : "") + "  hits " + w.hits));
    d.title = w.method;
    const x = el("span", "x", "✕"); x.onclick = async () => { try { await api("DELETE", "watchpoints?id=" + w.id); show(await api("GET", "state")); } catch (e) { say(e.message); } };
    d.append(x); box.append(d);
  }
}

function renderDisasm(v) {
  const box = $("disasm"); box.textContent = "";
  v.disasm.forEach((r, i) => {
    const d = el("div", "line" + (i === 0 ? " current" : ""));
    d.dataset.addr = r.addr;
    d.append(el("span", "gut"), el("span", "no", h6(r.addr)), el("span", "", r.bytes.padEnd(12) + "  " + r.text));
    d.onclick = () => { sel = { addr: r.addr }; for (const x of box.children) x.classList.remove("sel"); d.classList.add("sel"); };
    box.append(d);
  });
}

async function loadSource(file) {
  if (!srcCache[file]) srcCache[file] = (await api("GET", "source?file=" + encodeURIComponent(file))).lines;
  return srcCache[file];
}
async function openFile(file, line) {
  curFile = file;
  try { await drawSource(file, line, view && view.where.file === file ? view.where.line : null); } catch (e) { say(e.message); }
}
async function renderSource(v) {
  const box = $("source");
  if (!v.where.file) {
    box.textContent = v.debuginfo ? "No source for this address (" + (v.where.function || "?") + "): see the disassembly below." :
      "No source-level debug info (" + (v.reason || "none") + ").\nBuild with EXTRA_CFLAGS=-g; the disassembly below always works.";
    return;
  }
  const file = curFile && v.where.file === curFile ? curFile : v.where.file;
  if (v.where.file !== curFile) curFile = v.where.file;
  try { await drawSource(file, v.where.line, v.where.line); } catch (e) { box.textContent = e.message; }
}
async function drawSource(file, scrollTo, current) {
  const lines = await loadSource(file), box = $("source"), base = file.split("/").pop();
  box.textContent = "";
  lines.forEach((t, i) => {
    const n = i + 1, d = el("div", "line" + (current === n ? " current" : "") + (bpLines[base + ":" + n] ? " bp" : "") + (sel && sel.line === n && sel.file === file ? " sel" : ""));
    d.dataset.line = n;
    const g = el("span", "gut"); d.append(g, el("span", "no", String(n)), el("span", "", t));
    g.onclick = async (ev) => {
      ev.stopPropagation();
      try {
        if (bpLines[base + ":" + n]) await api("DELETE", "breakpoints?id=" + bpLines[base + ":" + n]);
        else await api("POST", "breakpoints", { file, line: n });
        show(await api("GET", "state"));
      } catch (e) { say(e.message); }
    };
    d.onclick = () => { sel = { file, line: n }; for (const x of box.children) x.classList.remove("sel"); d.classList.add("sel"); };
    box.append(d);
  });
  const cur = box.querySelector(".current") || box.children[(scrollTo || 1) - 1];
  if (cur) cur.scrollIntoView({ block: "center" });
}

// ---- controls
$("btn-attach").onclick = () => act("POST", "attach");
$("btn-resume").onclick = () => act("POST", "resume", { wait: false });
$("btn-pause").onclick = () => act("POST", "pause");
$("btn-into").onclick = () => act("POST", "step", { kind: "into" });
$("btn-over").onclick = () => act("POST", "step", { kind: "over" });
$("btn-out").onclick = () => act("POST", "step", { kind: "out" });
$("btn-line").onclick = () => act("POST", "step", { kind: "line" });
$("btn-reverse").onclick = () => act("POST", "reverse");
$("btn-runto").onclick = () => {
  if (!sel) return say("click a source line or a disassembly row first");
  act("POST", "run", { to: sel.line ? { file: sel.file, line: sel.line } : { addr: "0x" + sel.addr.toString(16) } });
};
$("btn-addexpr").onclick = async () => {
  try { await api("POST", "exprs", { expr: $("expr").value }); $("expr").value = ""; show(await api("GET", "state")); } catch (e) { say(e.message); }
};
$("btn-addbp").onclick = async () => {
  const s = $("bp-spec").value.trim(), cond = $("bp-cond").value.trim() || undefined;
  const m = /^(.+):(\d+)$/.exec(s);
  try { await api("POST", "breakpoints", m ? { file: m[1], line: Number(m[2]), cond } : { addr: s, cond }); show(await api("GET", "state")); } catch (e) { say(e.message); }
};
$("btn-addwp").onclick = async () => {
  try { await api("POST", "watchpoints", { addr: $("wp-addr").value.trim(), size: Number($("wp-size").value), mode: $("wp-mode").value }); show(await api("GET", "state")); }
  catch (e) { say(e.message); }
};
$("btn-scanwp").onclick = () => act("POST", "watchpoints/run", { bound: 5000 });
$("btn-mem").onclick = async () => {
  try {
    const a = $("mem-addr").value.trim();
    const m = await api("GET", "memory?addr=" + encodeURIComponent(a) + "&len=" + $("mem-len").value + ($("mem-io").checked ? "&io=1" : ""));
    const box = $("mem"); box.textContent = "";
    for (const r of m.rows) {
      const d = el("div", "line"); d.dataset.addr = r.addr;
      d.append(el("span", "no", h6(r.addr)), el("span", "", r.hex.replace(/(..)/g, "$1 ").padEnd(49) + r.ascii + "  "), el("span", "symb", r.symbol || ""));
      box.append(d);
    }
  } catch (e) { say(e.message); }
};
$("btn-hw").onclick = async () => {
  try {
    const d = await api("GET", "hw?panel=" + $("hwpanel").value), box = $("hwout"); box.textContent = "";
    const regs = d.registers;
    if (regs && regs.palette) {
      const p = el("div"); for (const c of regs.palette) { const s = el("span", "swatch"); s.style.background = c.css; s.title = "colour " + c.index + " $" + c.value.toString(16); p.append(s); }
      box.append(p);
    }
    box.append(el("pre", "", JSON.stringify(regs || d.values || {}, null, 1)));
    if (d.info) box.append(el("pre", "", d.info));
  } catch (e) { say(e.message); }
};
document.addEventListener("keydown", (ev) => {
  const k = { F5: "btn-resume", F6: "btn-pause", F10: "btn-over", F11: ev.shiftKey ? "btn-out" : "btn-into" }[ev.key];
  if (k) { ev.preventDefault(); $(k).click(); }
});

(async () => {
  try {
    const p = await api("GET", "panels"); for (const n of p.panels) $("hwpanel").append(new Option(n, n));
    const f = await api("GET", "files"); for (const n of f.files) $("file").append(new Option(n, n));
    $("file").onchange = () => openFile($("file").value, 1);
    show(await api("GET", "state"));
  } catch (e) { say(e.message); }
})();
