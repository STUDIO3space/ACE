// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// std_fit: the standard body fitted around ONE person (contract: scans.json "std_fit": "std_fit.json", beside it std_fit.bin.gz).
// Put this beside person.js and call it right after loadStd:   std = await applyStdFit(std, personBase, scans)
// (ace.js already knows layer 'fat'; FATLAYER arrives here as one more closed part with its real mesh.)
// bin = int16 x nv*3 (mm*10, added to the standard's positions), then for each entry of "geometry": int16 vn*3 (mm*10), uint16 in_ indices (local to the part).
// "hidden" = standard part ids not shown for this person (kept at 0 in this fit: hidden is [] unless a part could not pass the gate).
export function applyFit(std, fit, buf) {
  const nv = std.meta.nv; if (fit.nv !== nv) throw new Error('std_fit: nv ' + fit.nv + ' != ' + nv);
  const dq = new Int16Array(buf, 0, nv * 3);
  let extraV = 0, extraI = 0; for (const g of fit.geometry) { extraV += g.vn; extraI += g.in_; }
  const pos = new Float32Array((nv + extraV) * 3), idx = new Uint16Array(std.idx.length + extraI), ao = new Uint8Array(nv + extraV).fill(255);
  for (let i = 0; i < nv * 3; i++) pos[i] = std.pos[i] + dq[i] / 10;
  idx.set(std.idx); ao.set(std.ao.subarray(0, nv));
  const parts = std.parts.map((p) => Object.assign({}, p)), by = new Map(parts.map((p) => [p.id, p]));
  let at = nv * 6, v0 = nv, i0 = std.idx.length;
  for (const g of fit.geometry) {
    const p = by.get(g.id); if (!p) { at += g.vn * 6 + g.in_ * 2; continue; }
    const v = new Int16Array(buf.slice(at, at + g.vn * 6)); at += g.vn * 6;
    const f = new Uint16Array(buf.slice(at, at + g.in_ * 2)); at += g.in_ * 2;
    for (let k = 0; k < v.length; k++) pos[v0 * 3 + k] = v[k] / 10;
    idx.set(f, i0); Object.assign(p, { v0, vn: g.vn, i0, in_: g.in_ }); v0 += g.vn; i0 += g.in_;
  }
  const hide = new Set(fit.hidden || []);
  return Object.assign({}, std, { meta: Object.assign({}, std.meta, { nv: v0 }), parts: parts.filter((p) => !hide.has(p.id)), pos, idx, ao, fit });
}
export async function applyStdFit(std, base, scans) {
  if (!scans || !scans.std_fit) return std;
  const fit = await (await fetch(base + scans.std_fit)).json(), raw = await (await fetch(base + fit.bin)).arrayBuffer();
  const h = new Uint8Array(raw, 0, 2);
  const buf = (h[0] === 0x1f && h[1] === 0x8b) ? await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer() : raw;
  return applyFit(std, fit, buf);
}
