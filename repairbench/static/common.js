// Shared bits for RepairBench's pages.
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function zimUrl(path) { return "/zim/" + path.split("/").map(encodeURIComponent).join("/"); }
async function api(url, opts) {
  const r = await fetch(url, opts);
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(data.error || ("Error " + r.status));
  return data;
}
function post(url, body) {
  return api(url, { method: "POST", headers: { "Content-Type": "application/json", "X-RepairBench": "1" }, body: JSON.stringify(body || {}) });
}
function gb(bytes) { return (bytes / 1e9).toFixed(1) + " GB"; }
