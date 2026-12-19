"use strict";
// ST DevBench disassembler page: chunked infinite listing over /api/disasm/*.
const $ = (id) => document.getElementById(id);
const PAGE = 80, KEEP = 600;
let rows = [], sel = null, regionStart = null, end = 0, loading = false;

function url(path, extra) {
  const p = new URLSearchParams(extra || {});
  const s = $("src").value;
  if (s) p.set("src", s);
  if (s === "mem") {
    // addr is the listing position; base/len select the memory window
    p.set("base", $("memaddr").value); p.set("len", $("memlen").value);
  }
  return path + "?" + p;
}
async function api(path, extra, body) {
  const u = url(path, extra);
  const r = await fetch(u, body === undefined ? {} : { method: "POST", body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({ ok: false, error: "bad response" }));
  if (!r.ok) throw new Error(j.error || r.status);
  return j;
}
const hex = (n, w = 6) => n.toString(16).padStart(w, "0");
function say(m) { $("status").textContent = m; }

function render() {
  const out = [];
  for (const r of rows) {
    if (r.label) out.push(`<div class="label-row" data-a="${r.addr}">${r.label}:</div>`);
    let text = r.text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    if (r.target != null) text = text.replace(/(\S+)$/, `<span class="tgt" data-t="${r.target}">$1</span>`);
    out.push(`<div class="row ${r.kind === "code" ? "" : "data"} ${sel === r.addr ? "sel" : ""}" data-a="${r.addr}">` +
      `<span class="addr">${hex(r.addr)}</span><span class="hex">${r.bytes.slice(0, 16)}</span>` +
      `<span class="txt">${text}</span>${r.comment ? `<span class="cm"> ; ${r.comment}</span>` : ""}` +
      `${r.xrefs ? `<span class="cm"> [${r.xrefs}]</span>` : ""}</div>`);
  }
  $("list").innerHTML = out.join("");
}

async function load(addr, append) {
  if (loading) return;
  loading = true;
  try {
    const d = await api("/api/disasm/range", { addr: "0x" + addr.toString(16), count: PAGE });
    end = d.end;
    if (d.warning) say(d.warning); else say(`${d.source}: $${hex(d.base)}-$${hex(d.end)}${d.read_only ? " (read only)" : ""}`);
    if (append) { rows = rows.concat(d.rows.filter((r) => !rows.length || r.addr > rows[rows.length - 1].addr)).slice(-KEEP); }
    else { rows = d.rows; $("list").scrollTop = 0; }
    render();
    $("export").href = url("/api/disasm/export");
  } catch (e) { say(e.message); } finally { loading = false; }
}

$("list").addEventListener("scroll", () => {
  const l = $("list");
  if (l.scrollTop + l.clientHeight > l.scrollHeight - 200 && rows.length) {
    const last = rows[rows.length - 1];
    if (last.addr + last.size < end) load(last.addr + last.size, true);
  }
});
$("list").addEventListener("click", async (ev) => {
  const t = ev.target.closest(".tgt");
  if (t) return load(Number(t.dataset.t), false);
  const row = ev.target.closest("[data-a]");
  if (!row) return;
  const a = Number(row.dataset.a);
  if (regionStart !== null) {
    const kind = $("kind").value, s = regionStart; regionStart = null;
    await api("/api/disasm/annotate", {}, { region: { start: s, end: a, kind } });
    return load(rows[0].addr, false);
  }
  sel = a; render();
  try {
    const x = await api("/api/disasm/xrefs", { addr: "0x" + a.toString(16) });
    $("xrefs").innerHTML = x.xrefs.length ? x.xrefs.map((r) =>
      `<div class="xr" data-f="${r.from}">$${hex(r.from)} ${r.kind}${r.offset ? " +" + r.offset : ""}</div>`).join("") : "none";
  } catch (e) { $("xrefs").textContent = e.message; }
});
$("xrefs").addEventListener("click", (ev) => { const f = ev.target.dataset.f; if (f) load(Number(f), false); });

async function annotate(body) {
  if (sel === null) return say("click a row first");
  try { await api("/api/disasm/annotate", {}, Object.assign({ addr: "0x" + sel.toString(16) }, body)); await load(rows[0].addr, false); }
  catch (e) { say(e.message); }
}
$("lbl").onclick = () => { const v = prompt("Label (empty removes):"); if (v !== null) annotate({ label: v }); };
$("cmt").onclick = () => { const v = prompt("Comment (empty removes):"); if (v !== null) annotate({ comment: v }); };
$("region").onclick = () => { if (sel === null) return say("click the first row, then press this"); regionStart = sel; say("click the row where the region ends"); };
$("go").onclick = () => {
  const v = $("goto").value.trim();
  const m = /^(?:0x|\$)?([0-9a-f]+)$/i.exec(v);
  if (m) return load(parseInt(m[1], 16), false);
  say("enter an address (hex)");
};
$("capture").onclick = async () => {
  try { const c = await api("/api/disasm/coverage", {}, { action: "capture" }); say(`captured ${c.added} new addresses`); $("cov").textContent = JSON.stringify(c, null, 1); load(rows.length ? rows[0].addr : 0, false); }
  catch (e) { say(e.message); }
};
$("clearcov").onclick = async () => { try { await api("/api/disasm/coverage", {}, { action: "clear" }); load(rows.length ? rows[0].addr : 0, false); } catch (e) { say(e.message); } };
$("file").onchange = async () => {
  const f = $("file").files[0]; if (!f) return;
  const r = await fetch("/api/disasm/upload?name=" + encodeURIComponent(f.name), { method: "POST", body: await f.arrayBuffer() });
  if (!r.ok) return say((await r.json()).error);
  $("src").value = "prg"; load(0, false);
};
$("src").onchange = () => load(0, false);
load(0, false);
