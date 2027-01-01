// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// ACE: ONE solid, lit body = the standard body (std/) with one person folder over it (person.js). Tap a part: it comes forward, glows,
// and the note shows its real slice, what it does and its normal range. section.js adds peel, view cube, cuts and slice in place.
import * as THREE from './lib/three.module.min.js';
import { loadStd, loadPerson, standardFor } from './person.js';
import { applyStdFit } from './stdfit.js';
import { cutPart, makeViewer } from './slicewin.js';
import { createSection } from './section.js';
import { createDims, words } from './dims.js';

const $ = (id) => document.getElementById(id);
const qs = new URLSearchParams(location.search);
const STD = 'std/';
const WHO = qs.get('person') || 'person';          // the ONLY thing that changes between people; ?person=0 = the standard alone
const state = { mode: 'compare', suit: 'all', sel: -1, lowPower: qs.get('low') === '1', fps: 0 };
window.__ace = state;
let PERSON = null, ring = null, sec = null;

/* ---------- theme: dark = Tron frame + lit body; paper = shaded ink on the solid body ---------- */
const THEME = {
  dark: { bg: [0.03, 0.035, 0.04], ink: [0.1, 0.07, 0.05], paper: [1, 1, 1], acc: [1, 0.62, 0.16], glow: [0.22, 0.85, 0.95], gray: [0.215, 0.24, 0.285], paperMode: 0 },
  paper: { bg: [0.925, 0.875, 0.76], ink: [0.17, 0.09, 0.04], paper: [0.945, 0.9, 0.78], acc: [0.66, 0.22, 0.1], glow: [0.42, 0.22, 0.1], gray: [0.8, 0.78, 0.74], paperMode: 1 },
};
let theme = localStorage.getItem('ace-theme') || (matchMedia('(prefers-color-scheme: light)').matches ? 'paper' : 'dark');
if (qs.get('theme')) theme = qs.get('theme');
function applyTheme() {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name=theme-color]').content = theme === 'dark' ? '#101214' : '#cdbb94';
  const t = THEME[theme];
  for (const m of mats) {
    const u = m.uniforms; u.uBg.value.set(...t.bg); u.uInk.value.set(...t.ink); u.uPaper.value.set(...t.paper); u.uAcc.value.set(...t.acc); u.uGlow.value.set(...t.glow); u.uGray.value.set(...t.gray); u.uPaperMode.value = t.paperMode;
  }
  requestRender();
}

/* ---------- renderer ---------- */
const canvas = $('gl');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'default', preserveDrawingBuffer: !!qs.get('shot') });
renderer.autoClear = false; renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.LinearSRGBColorSpace;   // the shader's colours are final pixel values
let dpr = 1;
function setDpr() { dpr = (state.lowPower || (sec && sec.lite)) ? 1 : Math.min(window.devicePixelRatio || 1, 2); renderer.setPixelRatio(dpr); }

/* ---------- the body shader: solid, lit, with tissue colour, fibre, tendon, baked occlusion ---------- */
const VERT = `
attribute float aPart; attribute float aDiff; attribute vec3 aCol; attribute float aAO; attribute float aU; attribute vec3 aAxis; attribute float aKind;
uniform sampler2D uState; uniform float uN; uniform float uIsDetail; uniform float uBias;
varying vec3 vN; varying vec3 vP; varying vec3 vV; varying float vW; varying float vGlow; varying float vDiffShow; varying float vDiff; varying vec3 vCol; varying float vAO; varying float vU; varying vec3 vAx; varying float vKind; varying float vKnown; varying float vPart; varying float vHid;
void main(){
  vec4 st = texture2D(uState, vec2((aPart+0.5)/uN, 0.25));
  vHid = texture2D(uState, vec2((aPart+0.5)/uN, 0.75)).r;
  vW = st.r; vGlow = st.g; vDiffShow = st.b; vKnown = st.a; vDiff = aDiff; vCol = aCol; vAO = aAO; vU = aU; vAx = aAxis; vKind = aKind; vPart = aPart;
  vP = position;
  vec4 mv = modelViewMatrix * vec4(position,1.0);
  vV = mv.xyz;
  vN = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * mv;
  // the touched part comes forward in depth only, so nothing in front can hide it
  float b = min(uBias, max(0.0, -mv.z - 30.0)) * st.g;
  gl_Position.z = projectionMatrix[2][2] * (mv.z + b) + projectionMatrix[3][2];
}`;
const FRAG = `
precision highp float;
uniform vec3 uBg; uniform vec3 uInk; uniform vec3 uPaper; uniform vec3 uAcc; uniform vec3 uGlow; uniform vec3 uGray; uniform float uPaperMode; uniform float uIsDetail; uniform float uLod;
varying vec3 vN; varying vec3 vP; varying vec3 vV; varying float vW; varying float vGlow; varying float vDiffShow; varying float vDiff; varying vec3 vCol; varying float vAO; varying float vU; varying vec3 vAx; varying float vKind; varying float vKnown; varying float vPart; varying float vHid;
float hash(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x){ vec3 i = floor(x); vec3 f = fract(x); f = f*f*(3.0-2.0*f);
  return mix(mix(mix(hash(i+vec3(0,0,0)),hash(i+vec3(1,0,0)),f.x), mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x), f.y),
             mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x), mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x), f.y), f.z); }
float stripe(float x, float period, float wpx){
  float t = x / period; float fw = max(fwidth(t), 1e-5);
  float d = abs(fract(t + 0.5) - 0.5) / fw;
  float c = 1.0 - smoothstep(0.5*wpx - 0.5, 0.5*wpx + 0.5, d);
  return c * (1.0 - smoothstep(0.22, 0.45, fw));
}
void main(){
  if(vW < 0.01) discard;
  if(uIsDetail < 0.5 && vHid > 0.5) discard;
  vec3 n = normalize(vN); if(!gl_FrontFacing) n = -n;
  vec3 V = normalize(-vV);
  float ndv = clamp(dot(n, V), 0.0, 1.0);
  vec3 ax = normalize(vAx); vec3 ax2 = normalize(cross(ax, vec3(0.31,0.9,0.29)));
  // ---- albedo: natural tissue colour; unknown parts are the standard in light grey
  vec3 alb = vCol;
  float mott = vnoise(vP * 0.045) * 0.55 + vnoise(vP * 0.17) * 0.45;
  alb *= 0.86 + 0.28 * mott;
  float spec = 0.12, pw = 22.0;
  if(vKind < 1.5){            // muscle: fibres along the long axis, pale tendon at both ends
    float c = dot(vP, ax2) / 2.1; float fw = fwidth(c);
    float fib = (0.5 + 0.5 * sin(c * 6.2832 + vnoise(vP * 0.4) * 5.0)) * (1.0 - smoothstep(0.25, 0.7, fw));
    alb *= 1.0 - 0.13 * fib;
    float t = smoothstep(0.0, 0.17, vU) * smoothstep(0.0, 0.17, 1.0 - vU);
    alb = mix(vec3(0.88, 0.8, 0.66) * (0.92 + 0.1 * mott), alb, t);
    spec = 0.1 + 0.2 * (1.0 - t);
  } else if(vKind < 2.5){     // bone
    alb *= 0.94 + 0.12 * vnoise(vP * 0.5); spec = 0.07; pw = 14.0;
  } else { spec = 0.34; pw = 36.0; alb *= 0.96 + 0.08 * vnoise(vP * 0.9); }
  // three steps of evidence: 1 scanned = full natural colour; 0.5 partial = a hint of colour, about half as bright; 0 standard only = flat neutral grey, dim
  float tier = vKnown;
  if(uPaperMode < 0.5){
    if(tier < 0.25){ alb = uGray * (0.94 + 0.06 * mott); spec = 0.0; }
    else if(tier < 0.75){ alb = mix(vec3(dot(alb, vec3(0.3, 0.59, 0.11))), alb, 0.6) * 0.66; spec *= 0.4; }
    else { alb = min(alb * 1.26, vec3(1.0)); }
  }
  float dfi = clamp(vDiff * vDiffShow, 0.0, 1.0);
  alb = mix(alb, mix(alb, uAcc, 0.78), dfi);
  // ---- light: key (upper left front), fill (right), sky/ground, baked occlusion, soft wrap
  float ao = vAO;
  vec3 Lk = normalize(vec3(-0.5, 0.72, 0.62)); vec3 Lf = normalize(vec3(0.75, 0.05, 0.45)); vec3 Lb = normalize(vec3(0.1, 0.3, -0.9));
  float wrap = clamp((dot(n, Lk) + 0.4) / 1.4, 0.0, 1.0);
  float fill = clamp(dot(n, Lf) * 0.5 + 0.5, 0.0, 1.0);
  vec3 sky = vec3(0.62, 0.66, 0.74); vec3 gnd = vec3(0.22, 0.18, 0.15);
  vec3 hemi = mix(gnd, sky, n.y * 0.5 + 0.5);
  vec3 lit = alb * (hemi * 0.52 * ao + vec3(1.0, 0.96, 0.9) * 0.86 * wrap * mix(1.0, ao, 0.65) + vec3(0.8, 0.88, 1.0) * 0.16 * fill * ao);
  vec3 H = normalize(Lk + V); lit += vec3(1.0, 0.97, 0.92) * spec * pow(max(dot(n, H), 0.0), pw) * (0.4 + 0.6 * ao);
  float rim = pow(1.0 - ndv, 3.0);
  lit += alb * rim * 0.16 * clamp(dot(n, Lb) * 0.5 + 0.6, 0.0, 1.0) * (tier < 0.25 ? 0.3 : 1.0);
  vec3 col;
  float sel = vGlow;
  if(uPaperMode < 0.5){
    col = lit;
    col *= mix(0.32, 1.0, vW);                              // the rest steps back when one part is touched
    col += uGlow * sel * (1.2 * pow(1.0 - ndv, 2.6));     // the glow of the touched part
    col += uAcc * dfi * 0.2;
    col = col / (1.0 + 0.12 * col);                          // soft shoulder, no harsh clipping
  } else {
    // paper: the same solid body as a shaded ink wash, hatching follows the form in the shadows
    float L = clamp(dot(lit, vec3(0.3, 0.59, 0.11)) * 1.15, 0.0, 1.0);
    vec3 wash = mix(uInk, uPaper, smoothstep(0.05, 0.92, pow(L, 0.85)));
    vec3 tint = alb * 1.25;
    if(tier > 0.75){ wash = mix(wash, wash * (0.35 + tint * 0.9), 0.65); wash *= 0.78; }          // scanned: dark and saturated
    else if(tier > 0.25){ wash = mix(wash, wash * (0.5 + tint * 0.8), 0.4); wash = mix(wash, uPaper, 0.38); }
    else { wash = mix(wash, uPaper, 0.8); }                                                  // standard only: fades toward the paper
    float k = uLod; float l0 = floor(k); float f = fract(k); float p0 = 3.4 * exp2(l0);
    float h1 = mix(stripe(dot(vP, ax), p0, 1.0), stripe(dot(vP, ax), p0 * 2.0, 1.0), f);
    float h2 = mix(stripe(dot(vP, ax2 + ax * 0.6), p0 * 1.35, 0.9), stripe(dot(vP, ax2 + ax * 0.6), p0 * 2.7, 0.9), f);
    float hw = tier > 0.75 ? 1.0 : (tier > 0.25 ? 0.45 : 0.1);
    float hatch = (h1 * smoothstep(0.42, 0.22, L) * 0.55 + h2 * smoothstep(0.24, 0.1, L) * 0.6) * hw;
    wash = mix(wash, uInk, clamp(hatch, 0.0, 1.0));
    float rm = 1.0 - ndv; float aa = max(fwidth(rm), 1e-4);
    float edge = smoothstep(0.88 - aa, 0.88 + aa, rm) + smoothstep(0.012, 0.04, fwidth(-vV.z) / max(-vV.z, 1.0)) * 0.6;
    wash = mix(wash, uInk, clamp(edge, 0.0, 0.85));
    wash = mix(uPaper, wash, mix(0.35, 1.0, vW));
    wash = mix(wash, uAcc, dfi * 0.55);
    wash = mix(wash, mix(uAcc, uInk, 0.35), sel * 0.55 * pow(1.0 - ndv, 2.0));
    float g = hash(vec3(gl_FragCoord.xy * 0.37, 1.0)); wash *= 0.95 + 0.05 * g;
    col = wash;
  }
  gl_FragColor = vec4(col, 1.0);
}`;
const mats = [];
function makeMat() {
  const m = new THREE.ShaderMaterial({
    vertexShader: VERT, fragmentShader: FRAG, side: THREE.DoubleSide,
    uniforms: {
      uState: { value: null }, uN: { value: 1 }, uIsDetail: { value: 0 }, uBias: { value: 420 }, uLod: { value: 0 },
      uBg: { value: new THREE.Vector3() }, uInk: { value: new THREE.Vector3() }, uPaper: { value: new THREE.Vector3() }, uAcc: { value: new THREE.Vector3() },
      uGlow: { value: new THREE.Vector3() }, uGray: { value: new THREE.Vector3() }, uPaperMode: { value: 0 },
    },
  });
  mats.push(m); return m;
}

/* ---------- data: the standard body, then the person over it ---------- */
let man, parts = [], N = 0, geo, mesh, faceToPart, stateTex, stateData, bodyBox, P, IDX;
const scene = new THREE.Scene(); const matBase = makeMat();
const GROUP_OF = (p) => (p.layer === 'bone' || p.layer === 'joint') ? 0 : p.layer === 'vessel' ? 3 : p.layer === 'nerve' ? 4 : p.layer === 'muscle' ? (/diaphragm/i.test(p.label) ? 2 : 1)
  : (p.layer === 'skin' || p.layer === 'fat') ? 5 : (/heart|ventricle(?! of brain)|atrium|aorta|vena cava|pulmonary|coronary|cardiac/i.test(p.label) ? 3 : 2);
const KIND = { muscle: 1, bone: 2, joint: 2, organ: 3, vessel: 4, nerve: 5 };
const SUIT_SET = { all: new Set([0, 1, 2, 3, 4, 5]), muscle: new Set([1]), heart: new Set([0, 3]), lungs: new Set([0, 2]), brain: new Set([0, 4]), wild: new Set([0, 2, 3, 4]) };
const SYS_COLOR = { skin: '#c99478', fat: '#e2c66e', muscle: '#a8423a', bone: '#e3d8bd', joint: '#b9c9cf', organ: '#c4846a', vessel: '#b63a32', nerve: '#dcb84a', fluid: '#7fb4d0' };
const TIER = { scan: 1, different: 1, partial: 0.5, standard: 0 };
const hexToRgb = (h) => [parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255];
const axisOf = (sz) => (sz[0] >= sz[1] && sz[0] >= sz[2] ? 0 : (sz[1] >= sz[2] ? 1 : 2));

// How far is each point of a person's part from the standard shape of the same part? A grid of the standard's points (corners,
// edge middles, face middles) answers it. Under `far` mm = the same. Returns 0..1 per point for the difference view.
function differFrom(std, twins, pos, far) {
  const cell = far * 2, grid = new Map(), key = (x, y, z) => ((x + 512) * 1024 + (y + 512)) * 1024 + (z + 512);
  const put = (x, y, z) => { const k = key(Math.floor(x / cell), Math.floor(y / cell), Math.floor(z / cell)); let a = grid.get(k); if (!a) grid.set(k, a = []); a.push(x, y, z); };
  const S = std.pos;
  for (const t of twins) for (let f = 0; f < t.in_; f += 3) {
    const a = (std.idx[t.i0 + f] + t.v0) * 3, b = (std.idx[t.i0 + f + 1] + t.v0) * 3, c = (std.idx[t.i0 + f + 2] + t.v0) * 3;
    for (const [wa, wb, wc] of [[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5], [1 / 3, 1 / 3, 1 / 3]])
      put(S[a] * wa + S[b] * wb + S[c] * wc, S[a + 1] * wa + S[b + 1] * wb + S[c + 1] * wc, S[a + 2] * wa + S[b + 2] * wb + S[c + 2] * wc);
  }
  const out = new Float32Array(pos.length / 3); let sum = 0, over = 0;
  for (let i = 0; i < out.length; i++) {
    const x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2], cx = Math.floor(x / cell), cy = Math.floor(y / cell), cz = Math.floor(z / cell);
    let best = (cell) * (cell);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
      const a = grid.get(key(cx + dx, cy + dy, cz + dz)); if (!a) continue;
      for (let j = 0; j < a.length; j += 3) { const d = (a[j] - x) ** 2 + (a[j + 1] - y) ** 2 + (a[j + 2] - z) ** 2; if (d < best) best = d; }
    }
    const d = Math.sqrt(best); sum += d; if (d > far) over++;
    out[i] = Math.max(0, Math.min(1, (d - far) / (far * 0.5)));
  }
  return { a: out, mean: sum / out.length, share: over / out.length };
}

let differMM = 8, STDB = null, GONE = new Map();
function ensureDiff(p) {
  if (p.diff !== undefined || !p.row) return p.diff;
  p.diff = null;
  if (p.tier === 1 && p.row.use === 'measured' && p.twinList.length) {   // differences only for measured pieces
    const mine = P.slice(p.v0 * 3, (p.v0 + p.vn) * 3), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (const t of p.twinList) for (let k = t.v0 * 3; k < (t.v0 + t.vn) * 3; k += 3) for (let a = 0; a < 3; a++) { lo[a] = Math.min(lo[a], STDB.pos[k + a]); hi[a] = Math.max(hi[a], STDB.pos[k + a]); }
    for (let k = 0; k < mine.length; k++) mine[k] += (lo[k % 3] + hi[k % 3]) / 2 - p.centre[k % 3];
    p.diff = differFrom(STDB, p.twinList, mine, differMM);
    geo.attributes.aDiff.array.set(p.diff.a, p.v0); geo.attributes.aDiff.needsUpdate = true;
  }
  return p.diff;
}
async function load() {
  // no standard body on this computer yet: say what to get, and offer the one button (materials.js)
  if (!(await fetch(STD + 'std.json', { method: 'HEAD' }).then((r) => r.ok).catch(() => false))) { const m = await import('./materials.js'); await m.open(); return new Promise(() => {}); }   // nothing of the body page runs until the body exists (the page reloads then)
  const [std, person] = await Promise.all([loadStd(STD), WHO === '0' || !/^[\w-]+$/.test(WHO) ? null : loadPerson(THREE, WHO + '/').catch((e) => { console.error(e); setTimeout(() => toast('The person folder could not be read. This is the standard body.'), 500); return null; })]);
  // std_fit: the standard drawn around THIS person (moved parts, their skin and fat). Differences are still measured against the untouched std.
  let fitted = std;
  if (person) fitted = await fetch(person.base + 'scans.json').then((r) => r.json()).then((s) => applyStdFit(std, person.base, s)).catch((e) => { console.error(e); return std; });
  man = fitted.meta; PERSON = person; STDB = std;
  const stdById = new Map(std.parts.map((p) => [p.id, p]));
  const people = person ? person.parts : [];
  for (const { row } of people) {       // what each of the person's parts is in the standard, when the folder does not say
    row.text = row.text || row.does || '';
    if (row.text.length < 24) row.text = '';
    if (!row.stands && !row.twin && !stdById.has(String(row.id))) { const t = standardFor(row.name, std.parts); row.twin = t; row.stands = row.state === 'partial' && row.method === 'scan' ? [] : t; }
    if (/_/.test(row.name)) { const w = String(row.name).split('_'), side = w.includes('left') ? 'left ' : w.includes('right') ? 'right ' : ''; row.name = side + w.filter((x) => x !== 'left' && x !== 'right').join(' ').replace('vertebrae', 'vertebra'); }
    row.name = String(row.name).charAt(0).toUpperCase() + String(row.name).slice(1);
  }
  for (const row of (person ? person.absent : [])) if (!row.stands && !stdById.has(String(row.id))) row.stands = standardFor(row.name, std.parts);
  differMM = 10;
  // which standard parts does the person's own take the place of: the same id, or the ones the row says it stands for
  const gone = GONE = new Map();
  const idOf = (row) => (stdById.has(String(row.id)) || /^\d+$/.test(String(row.id)) ? 'mine-' + row.id : String(row.id));
  for (const { row } of people) for (const id of [String(row.id), ...(row.stands || [])]) if (stdById.has(id)) gone.set(id, idOf(row));
  for (const row of (person ? person.absent : [])) for (const id of [String(row.id), ...(row.stands || [])]) if (stdById.has(id)) gone.set(id, null);   // absent stays absent
  const keep = fitted.parts;
  const goneFor = new Set();
  for (const row of (person ? person.absent : [])) for (const id of [String(row.id), ...(row.stands || [])]) goneFor.add(id);
  let nv = 0, ni = 0; for (const p of keep) { nv += p.vn; ni += p.in_; } for (const x of people) { nv += x.mesh.pos.length / 3; ni += x.mesh.idx.length; }
  P = new Float32Array(nv * 3); IDX = new Uint32Array(ni);
  const aoB = new Uint8Array(nv), aDiff = new Float32Array(nv), list = []; let v = 0, f = 0;
  const addPart = (pos, idx, meta) => {
    const n = pos.length / 3; P.set(pos, v * 3); for (let k = 0; k < idx.length; k++) IDX[f + k] = idx[k] + v;
    list.push(Object.assign(meta, { v0: v, vn: n, i0: f, in_: idx.length })); v += n; f += idx.length;
  };
  for (const p of keep) {
    aoB.set(fitted.ao.subarray(p.v0, p.v0 + p.vn), v);
    addPart(fitted.pos.subarray(p.v0 * 3, (p.v0 + p.vn) * 3), fitted.idx.subarray(p.i0, p.i0 + p.in_),
      { id: p.id, label: p.label, layer: p.layer, color: p.color, say: p.say, norm: p.norm, source: p.source, connects: p.connects || [], tier: 0, known: false, row: null, replaced: gone.has(p.id), absent: goneFor.has(p.id) });
  }
  for (const { row, mesh: m } of people) {
    const twinIds = [...new Set([...(row.twin || []), ...(row.stands || []), String(row.id)])];
    const twins = twinIds.map((id) => stdById.get(id)).filter(Boolean), t = twins[0];
    const tier = TIER[row.state] != null ? TIER[row.state] : 0;
    aoB.fill(232, v, v + m.pos.length / 3);
    addPart(m.pos, m.idx, { id: idOf(row), pid: String(row.id), label: row.name, layer: SYS_COLOR[row.system] ? row.system : 'organ', color: row.color || (t && t.color) || SYS_COLOR[row.system] || '#c4846a',
      say: row.text || (t && t.say) || 'No description came with this part.', norm: (twins.find((q) => q.norm) || {}).norm || null, source: null,
      connects: [...new Set(twins.flatMap((q) => q.connects || []))].filter((id) => !twinIds.includes(id)), tier, known: tier > 0, row, twinList: twins });
  }
  parts = list.map((p, i) => {
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (let k = p.v0 * 3; k < (p.v0 + p.vn) * 3; k += 3) for (let a = 0; a < 3; a++) { const q = P[k + a]; if (q < lo[a]) lo[a] = q; if (q > hi[a]) hi[a] = q; }
    Object.assign(p, { i, lo, hi, centre: [0, 1, 2].map((a) => (lo[a] + hi[a]) / 2), size: [0, 1, 2].map((a) => hi[a] - lo[a]) });
    return Object.assign(p, { g: GROUP_OF(p), rgb: hexToRgb(p.color), skull: p.layer === 'bone' && p.centre[1] > 45 });
  });
  N = parts.length;
  const aPart = new Float32Array(nv), aCol = new Float32Array(nv * 3), aAO = new Float32Array(nv), aU = new Float32Array(nv), aAxis = new Float32Array(nv * 3), aKind = new Float32Array(nv);
  faceToPart = new Uint16Array(ni / 3);
  for (const p of parts) {
    const ai = axisOf(p.size), ext = Math.max(1e-3, p.size[ai]);
    for (let k = 0; k < p.vn; k++) {
      const q = p.v0 + k, a = q * 3;
      aPart[q] = p.i; aCol[a] = p.rgb[0]; aCol[a + 1] = p.rgb[1]; aCol[a + 2] = p.rgb[2]; aAO[q] = aoB[q] / 255;
      aU[q] = p.row ? 0.5 : Math.max(0, Math.min(1, (P[a + ai] - p.lo[ai]) / ext));   // no painted tendon ends on a shape that came from a scan
      aAxis[a + ai] = 1; aKind[q] = KIND[p.layer] || 3;
    }
    for (let t = 0; t < p.in_ / 3; t++) faceToPart[p.i0 / 3 + t] = p.i;
  }
  geo = new THREE.BufferGeometry();
  const at = (name, arr, n) => geo.setAttribute(name, new THREE.BufferAttribute(arr, n));
  at('position', P, 3); at('aPart', aPart, 1); at('aDiff', aDiff, 1); at('aCol', aCol, 3); at('aAO', aAO, 1); at('aU', aU, 1); at('aAxis', aAxis, 3); at('aKind', aKind, 1);
  geo.setIndex(new THREE.BufferAttribute(IDX, 1));
  geo.computeVertexNormals(); geo.computeBoundingSphere(); geo.computeBoundingBox();
  bodyBox = geo.boundingBox.clone();
  stateData = new Float32Array(N * 8);
  stateTex = new THREE.DataTexture(stateData, N, 2, THREE.RGBAFormat, THREE.FloatType); stateTex.minFilter = stateTex.magFilter = THREE.NearestFilter; stateTex.needsUpdate = true;
  matBase.uniforms.uState.value = stateTex; matBase.uniforms.uN.value = N;
  mesh = new THREE.Mesh(geo, matBase); mesh.frustumCulled = false; mesh.raycast = quickRay; scene.add(mesh);
  const rnd = (() => { let s = 12345; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; })();
  for (const p of parts) {
    const k = Math.min(p.vn, 26); p.samp = new Float32Array(k * 3);
    for (let j = 0; j < k; j++) { const q = p.v0 + Math.floor(rnd() * p.vn); p.samp.set(P.subarray(q * 3, q * 3 + 3), j * 3); }
  }
}

// a ray only looks inside the parts whose box it crosses, so a tap answers at once on a phone
const rBox = new THREE.Box3(), rA = new THREE.Vector3(), rB = new THREE.Vector3(), rC = new THREE.Vector3(), rHit = new THREE.Vector3();
function quickRay(raycaster, out) {
  const r = raycaster.ray;
  for (const p of parts) {
    if (sec && sec.alpha(p.i) < 0.5) continue;
    rBox.min.fromArray(p.lo); rBox.max.fromArray(p.hi); if (!r.intersectsBox(rBox)) continue;
    for (let f = p.i0; f < p.i0 + p.in_; f += 3) {
      rA.fromArray(P, IDX[f] * 3); rB.fromArray(P, IDX[f + 1] * 3); rC.fromArray(P, IDX[f + 2] * 3);
      if (r.intersectTriangle(rA, rB, rC, false, rHit)) out.push({ distance: r.origin.distanceTo(rHit), point: rHit.clone(), faceIndex: f / 3, object: this });
    }
  }
}

/* ---------- layers (suits) and the three body modes ---------- */
function applyState() {
  const set = SUIT_SET[state.suit] || SUIT_SET.all, view = state.mode;
  for (const p of parts) {
    const o = p.i * 4, sel = p.i === state.sel ? 1 : 0;
    let w = (set.has(p.g) || (p.skull && state.suit === 'muscle')) ? 1 : 0; if (p.skull && state.suit === 'brain') w = 0;
    // the four views: compare = the person with the standard behind; standard = the standard alone; scan and images = only what a scan shows
    const shows = view === 'standard' ? !p.row : view === 'compare' ? (p.row ? true : !p.replaced && !p.absent) : (!!p.row && p.tier > 0);
    if (!shows) w = 0;
    let kn = view === 'standard' ? 0.5 : p.tier; const dsh = view === 'compare' ? 1 : 0;
    if (state.force != null) kn = state.force;
    if (state.only && p.layer !== state.only) w = 0;
    if (state.sel >= 0 && !sel && w > 0) w = 0.45;     // the rest steps back
    if (sel && shows) w = 1;
    if (dimsOn && !sel) w = 0;                             // nothing stands in front of the part being measured
    if (dimsOn && sel) w = 0;                              // dims.js draws the tapped part itself, coloured, with its lines
    if (dimsOn && !sel && p.row && dimsNear.has(p.pid)) w = 1;
    stateData[o] = w; stateData[o + 1] = sel; stateData[o + 2] = dsh; stateData[o + 3] = kn;
  }
  stateTex.needsUpdate = true;
  document.querySelectorAll('.suit').forEach(b => b.setAttribute('aria-pressed', b.dataset.suit === state.suit));
  if (sec) sec.redraw();
  requestRender();
}
// what the camera frames: the whole body, or in the scan views just what the scans hold
function shownBox() {
  if (state.mode !== 'scan' && state.mode !== 'images') return bodyBox;
  const b = new THREE.Box3(), v = new THREE.Vector3();
  for (const p of parts) if (p.row && p.tier > 0) { b.expandByPoint(v.fromArray(p.lo)); b.expandByPoint(v.fromArray(p.hi)); }
  return b.isEmpty() ? bodyBox : b;
}
function suitFor(p) { const cur = SUIT_SET[state.suit]; if (cur && (cur.has(p.g) || (p.skull && state.suit === 'muscle'))) return state.suit; return 'all'; }

/* ---------- camera ---------- */
const FOV = 28;
const cam3 = new THREE.PerspectiveCamera(FOV, 0.5, 20, 9000);
const cam = { tx: 0, ty: -600, tz: 0, yaw: 0, pitch: 0.04, dist: 3800, shift: 0 };
let tween = null;
const winRect = () => $('c0').getBoundingClientRect();
function fitDist(w, h, aspect) { const t = 2 * Math.tan(FOV * Math.PI / 360); return Math.max(h * 1.06 / t, w * 0.92 / (aspect * t)); }
function fullView() {
  const r = winRect(); const a = Math.max(0.05, r.width / Math.max(1, r.height)); const b = shownBox(); const sz = b.getSize(new THREE.Vector3());
  return { tx: (b.min.x + b.max.x) / 2, ty: (b.min.y + b.max.y) / 2, tz: (b.min.z + b.max.z) / 2, dist: fitDist(sz.x * 0.82, sz.y, a), shift: 0 };
}
function partView(p) {
  const r = winRect(); const a = Math.max(0.05, r.width / Math.max(1, r.height)); const [sx, sy, sz] = p.size;
  const d = Math.max(fitDist(Math.max(sx, sz * 0.5, 30) * 2.5, Math.max(sy, 30) * 2.1, a), 360);
  return { tx: p.centre[0], ty: p.centre[1], tz: p.centre[2], dist: Math.min(d, fullView().dist), shift: 0 };
}
function goTo(target, ms = 650) {
  const from = { ...cam }; const to = { ...from, ...target };
  if (to.yaw !== undefined) { let d = to.yaw - from.yaw; d = ((d + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; to.yaw = from.yaw + d; }
  tween = { from, to, t0: performance.now(), ms }; requestRender();
}
function stepTween(now) {
  if (!tween) return false;
  const k = Math.max(0, Math.min(1, (now - tween.t0) / tween.ms)), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
  for (const key of ['tx', 'ty', 'tz', 'yaw', 'pitch', 'shift']) cam[key] = tween.from[key] + (tween.to[key] - tween.from[key]) * e;
  cam.dist = Math.exp(Math.log(tween.from.dist) + (Math.log(tween.to.dist) - Math.log(tween.from.dist)) * e);
  if (k >= 1) { tween = null; } return true;
}
function placeCam() {
  const r = winRect(); const cp = Math.cos(cam.pitch);
  cam3.aspect = r.width / r.height;
  cam3.position.set(cam.tx + cam.dist * Math.sin(cam.yaw) * cp, cam.ty + cam.dist * Math.sin(cam.pitch), cam.tz + cam.dist * Math.cos(cam.yaw) * cp);
  if (sec) sec.up(cam, cam3.up); else cam3.up.set(0, 1, 0); cam3.lookAt(cam.tx, cam.ty, cam.tz);
  if (cam.shift) cam3.setViewOffset(r.width, r.height, 0, cam.shift * r.height, r.width, r.height); else cam3.clearViewOffset();
  cam3.updateProjectionMatrix(); cam3.updateMatrixWorld();
}

/* ---------- render on demand: nothing is drawn while the body is still ---------- */
let raf = 0, last = 0, frames = 0, fpsT = 0, gesturing = false;
function requestRender() { if (!raf) raf = requestAnimationFrame(frame); }
function frame(now) {
  raf = 0; if (!mesh) return;
  if (state.lowPower && now - last < 33) { raf = requestAnimationFrame(frame); return; }
  const moving = stepTween(now); last = now; draw();
  frames++; if (now - fpsT > 1000) { state.fps = frames * 1000 / (now - fpsT); frames = 0; fpsT = now; }
  if (moving || tween || gesturing) raf = requestAnimationFrame(frame);
}
function draw() {
  const W = innerWidth, H = innerHeight;
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) renderer.setSize(W, H, false);
  placeCam(); const t = THEME[theme]; const r = winRect();
  if (dims) dimsFrame(r);
  renderer.setScissorTest(true);
  renderer.setScissor(0, 0, W, H); renderer.setViewport(0, 0, W, H); renderer.setClearColor(0x000000, 0); renderer.clear();
  const x = r.left, y = H - r.bottom;
  renderer.setViewport(x, y, r.width, r.height); renderer.setScissor(x, y, r.width, r.height);
  renderer.setClearColor(new THREE.Color(...t.bg), 1); renderer.clear();
  const pxPerMM = r.height / (2 * Math.tan(FOV * Math.PI / 360) * cam.dist);
  const lod = Math.max(-6, Math.min(8, Math.log2(7 / (3.4 * pxPerMM)))); for (const m of mats) m.uniforms.uLod.value = lod;
  if (sec) sec.frame(pxPerMM);
  leadFrame(r);
  liftRing();
  renderer.render(scene, cam3); renderer.setScissorTest(false);
}

/* ---------- picking: everything answers a tap; touching the chosen part again peels to what lies behind it ---------- */
const ray = new THREE.Raycaster(); const v3 = new THREE.Vector3();
const inWin = (x, y) => { const r = winRect(); return x >= r.left - 2 && x <= r.right + 2 && y >= r.top - 2 && y <= r.bottom + 2; };
function rayAt(x, y) { const r = winRect(); placeCam(); ray.setFromCamera(new THREE.Vector2((x - r.left) / r.width * 2 - 1, -((y - r.top) / r.height * 2 - 1)), cam3); }
function hitsAt(x, y) { rayAt(x, y); const seen = new Set(), out = []; for (const h of ray.intersectObject(mesh, false)) { if (sec && !sec.hitOK(h)) continue; const pi = faceToPart[h.faceIndex]; if (!seen.has(pi)) { seen.add(pi); out.push(pi); } } return out; }
const visible = (i) => stateData[i * 4] > 0.01 && (!sec || sec.alpha(i) > 0.5);
function pick(x, y) {
  const hits = hitsAt(x, y); for (const i of hits) if (visible(i)) return i;
  const r = winRect(); let best = -1, bd = 1e9;
  for (const p of parts) { if (!visible(p.i)) continue; const s = p.samp; for (let j = 0; j < s.length; j += 3) { v3.set(s[j], s[j + 1], s[j + 2]).project(cam3); if (v3.z > 1) continue; const d = Math.hypot((v3.x * 0.5 + 0.5) * r.width + r.left - x, (-v3.y * 0.5 + 0.5) * r.height + r.top - y); if (d < bd) { bd = d; best = p.i; } } }
  return bd < 60 ? best : -1;
}

/* ---------- the note: real slice, what it does, normal range, where the shape came from ---------- */
const msg = { box: $('cap'), body: $('msgb'), t: $('mt'), say: $('say'), meas: $('meas'), conn: $('conn'), clar: $('clar'), scan: $('scan'), ref: $('ref'), cred: $('cred') };
const pretty = (n) => n.charAt(0).toUpperCase() + n.slice(1);
const cm = (mm) => (mm / 10).toFixed(1);
let viewer = null;
// Nothing ever opens over the body: the caption has its own fixed place at the foot of the window.
function layout() {}
function idleNote() {
  $('close').hidden = true; if (viewer) viewer.clear(); hideRing(); shutSlice(); msg.scan.hidden = true; about();
}
function line(el, text) { const d = document.createElement('p'); d.textContent = text; el.appendChild(d); return d; }
function link(el, text, url) { const a = document.createElement('a'); a.textContent = text; a.href = url; a.target = '_blank'; a.rel = 'noopener'; el.appendChild(a); return a; }
const STD_SET = 'BodyParts3D 4.0, © The Database Center for Life Science, CC BY 4.0; gaps filled from the Human Reference Atlas (HuBMAP), CC BY 4.0';
const BADGE = (p) => state.mode === 'standard' && !p.row ? 'Standard' : p.row && p.row.state === 'different' ? 'Unusual' : p.tier === 1 ? 'Scan' : p.tier ? 'Part scan' : 'Standard';
const METHOD = { scan: 'cut from the scan itself', bend: 'a standard shape bent to fit what the scan shows around it', learned: 'worked out from other bodies', average: 'the average standard shape' };

/* ---------- the person's slices through a part ---------- */
function slicesFor(p) {
  if (!PERSON || !p.row) return null;
  const src = p.row.source && typeof p.row.source === 'object' ? p.row.source : null;
  const scans = [...PERSON.scans].sort((a, b) => (src && b.label === src.scan && (!src.series || b.series === src.series)) - (src && a.label === src.scan && (!src.series || a.series === src.series)));
  for (const scan of scans) {
    const list = scan.slices.filter((s) => {
      let lo = 0, hi = 0; for (let a = 0; a < 3; a++) { const x = p.lo[a] * s.normal[a], y = p.hi[a] * s.normal[a]; lo += Math.min(x, y); hi += Math.max(x, y); }
      return s.d > lo + 0.5 && s.d < hi - 0.5 && cutPart(P, IDX, p.i0, p.in_, s).length > 8;
    }).sort((a, b) => a.n - b.n);
    if (list.length) return { scan, list };
  }
  return null;
}
// every person's part crossing this slice, cut from the shape that is on screen. mine = the tapped one.
function cutsOn(s, pick) {
  const mine = [], others = [], ring3 = [], each = {};
  for (const p of parts) {
    if (!p.row) continue;
    let lo = 0, hi = 0; for (let a = 0; a < 3; a++) { const x = p.lo[a] * s.normal[a], y = p.hi[a] * s.normal[a]; lo += Math.min(x, y); hi += Math.max(x, y); }
    if (s.d < lo || s.d > hi) continue;
    const seg = cutPart(P, IDX, p.i0, p.in_, s, p.i === pick ? ring3 : null);
    if (!seg.length) continue;
    each[p.id] = seg; const to = p.i === pick ? mine : others; for (const q of seg) to.push(q);
  }
  return { mine, others, ring: ring3, each };
}

/* ---------- the cut edge on the body, where the slice really is ---------- */
function makeRing() {
  const g = new THREE.BufferGeometry(), m = new THREE.LineBasicMaterial({ color: 0xffd400, depthTest: false, depthWrite: false, transparent: true, toneMapped: false });
  const l = new THREE.LineSegments(g, m); l.renderOrder = 20; l.frustumCulled = false; l.visible = false; scene.add(l);
  return l;
}
function showRing(pts) { if (!ring) return; ring.geometry.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3)); ring.visible = pts.length > 0; }
function hideRing() { if (ring) ring.visible = false; }
function liftRing() {}

/* ---------- a slice opened in its place in the body ---------- */
let curPic = null;
function shutSlice() { exitSlice(); }
// cut edges come as one flat run of numbers; drawing and finding want one [x1, y1, x2, y2] per line
const segments = (each) => Object.fromEntries(Object.entries(each).map(([id, f]) => [id, Array.from({ length: f.length / 4 }, (_, i) => f.slice(i * 4, i * 4 + 4))]));
// a scan slice in section.js's form. Its outlines are again the parts' own cut edges.
function sectionSlice(s, scan) {
  const r = cutsOn(s, -1), a = s.axis, [w, h] = s.size;
  const at = (x, y) => [0, 1, 2].map((k) => s.o[k] + s.u[k] * x + s.v[k] * y);
  const dir = a === 0 ? 'side' : a === 1 ? 'across' : 'front', mid = at(w / 2, h / 2);
  return { id: `${scan.label}-${s.n}`, dir, pos: mid[a], url: s.url, size: [w * Math.hypot(...s.u), h * Math.hypot(...s.v)], center: [mid[0], mid[1]], corners: [at(0, 0), at(w, 0), at(0, h), at(w, h)], outlines: segments(r.each),
    ref: { scan: scan.label + (scan.example ? ' (public example)' : ''), date: scan.date || 'date not published', series: scan.series, n: s.n, of: scan.of } };
}

const sizeOf = (p) => [0, 1, 2].map((k) => cm(p.hi[k] - p.lo[k]));
function dataLines(p) {
  msg.meas.textContent = ''; msg.meas.style.display = '';
  const r = p.row, measured = !!(r && p.tier > 0 && r.use === 'measured');
  if (measured && p.tier === 1 && r.volume_ml != null) line(msg.meas, `Measured on this scan: ${r.volume_ml} mL${r.size_mm ? `, ${cm(r.size_mm[0])} × ${cm(r.size_mm[1])} × ${cm(r.size_mm[2])} cm (side, front to back, tall)` : ''}.`);
  if (measured && p.tier < 1) line(msg.meas, 'The scan holds only part of this. That part is shown as scanned and is not compared with the standard.');
  if (!r || !p.tier) {
    line(msg.meas, r ? `No scan behind this part. Its shape is ${METHOD[r.method] || 'the standard one'}.` : 'No scan behind this part. It is the standard shape.');
    const [x, y, z] = sizeOf(p); line(msg.meas, `Size in the standard body: ${x} × ${z} × ${y} cm (side, front to back, tall).`);
  } else if (!measured) line(msg.meas, 'Scanned, but it has not passed the edge check, so nothing about this person is measured here.');
  else line(msg.meas, `Shape: ${METHOD[r.method] || r.method}${r.error_mm != null ? `, typically within ${r.error_mm} mm` : ''}.`);
  if (p.norm) { line(msg.meas, 'Normal range:'); for (const t of p.norm.rows) line(msg.meas, t); }
  else line(msg.meas, 'No normal range found.');
}
function credits(p, pic) {
  msg.cred.textContent = '';
  if (pic) {
    const s = pic.scan;
    line(msg.cred, `${s.about || ''} ${s.note || ''}`.trim());
    if (s.url) { const l = line(msg.cred, ''); link(l, s.dataset || s.label, s.url); if (s.license) { l.appendChild(document.createTextNode(', ')); link(l, s.license, s.license_url); } if (s.paper) { l.appendChild(document.createTextNode('. ')); link(l, s.paper, s.paper_url); } }
    line(msg.cred, 'Yellow line: the edge of the 3D part itself where it crosses this slice.');
  }
  if (!p.row) line(msg.cred, `Anatomy set: ${STD_SET}.`);
}
function select(i) {
  state.sel = i;
  if (i < 0) { curPic = null; idleNote(); dimsShow(); applyState(); goTo({ ...fullView(), yaw: 0.45, pitch: 0.3 }, 500); return; }
  const p = parts[i]; state.suit = suitFor(p);
  shutSlice();
  msg.t.textContent = pretty(p.label);
  msg.clar.textContent = p.row && p.tier > 0 && p.row.use === 'measured' ? BADGE(p) + ', measured' : BADGE(p) + ', educational';
  msg.say.textContent = p.say;
  dataLines(p);
  msg.conn.textContent = ''; const byId = new Map(parts.map((q) => [q.id, q]));
  const lbl = document.createElement('span'); lbl.textContent = 'Touches '; msg.conn.appendChild(lbl);
  const links = [...new Set(p.connects.map((c) => (state.mode === 'standard' || !GONE.has(c) ? c : GONE.get(c))))].filter((c) => c && c !== p.id && byId.has(c)).slice(0, 3);
  for (const c of links) { const q = byId.get(c); const a = document.createElement('a'); a.textContent = q.label; a.onclick = (e) => { e.stopPropagation(); select(q.i); }; msg.conn.appendChild(a); msg.conn.appendChild(document.createTextNode(' ')); }
  msg.conn.style.display = links.length ? '' : 'none';
  curPic = p.tier > 0 ? slicesFor(p) : null;
  credits(p, curPic);
  msg.scan.hidden = true; hideRing(); if (viewer) viewer.clear();
  if (sec) sec.setPicked(i);
  // its real slice lights up where it was taken, inside the body
  if (curPic) {
    const { scan, list } = curPic, src = p.row.source && typeof p.row.source === 'object' ? p.row.source : {};
    let s = list.find((q) => q.n === src.best) || list[Math.floor(list.length / 2)];
    enterSlice(scan, s.n, i);
  }
  dimsShow();
  msg.body.scrollTop = 0;
  applyState();
  const yaw = (p.centre[2] < (bodyBox.min.z + bodyBox.max.z) / 2 - 25) ? Math.PI : 0;
  let look = { yaw, pitch: curPic ? 0.3 : 0.04 };
  const first = dimsOn && dims.state().rows.find((q) => q.kind === 'line');
  if (first) { const f = dims.faceOn(first); look = { yaw: Math.atan2(f.dir.x, f.dir.z), pitch: Math.asin(Math.max(-0.98, Math.min(0.98, f.dir.y))) }; }
  goTo({ ...partView(p), ...look }, 700);   // a little from above, so the slice ring on the part reads as a ring
}

/* ---------- where everything came from ---------- */
function about() {
  msg.t.textContent = PERSON ? (PERSON.scans[0] && PERSON.scans[0].example ? 'Public example' : 'This body') : 'The standard body'; msg.clar.textContent = '';
  $('dimsay').textContent = '';
  msg.say.textContent = `${PERSON && PERSON.scans[0] ? PERSON.scans[0].about + (PERSON.scans[0].example ? ' Height and weight not published. ' : ' ') : ''}` + (PERSON && PERSON.scans.some((s) => s.unplaced) ? 'Not placed on the body (kept as pictures, not drawn on it): ' + PERSON.scans.filter((s) => s.unplaced).map((s) => s.label + ', ' + s.unplaced).join('; ') + '. ' : '') + 'ACE: Anatomical Comparison Environment. Bright: from a scan. Half bright: partly in a scan. Grey: the standard body. Amber: a shape more than 10 mm from the standard. Not a medical reading.';
  msg.meas.textContent = ''; msg.meas.style.display = ''; msg.conn.style.display = 'none'; msg.cred.textContent = '';
  const other = parts.filter((p) => p.row && p.row.state === 'different'), gone = PERSON ? PERSON.absent : [];
  if (gone.length) line(msg.meas, `Not present in this person (left empty, not filled in): ${gone.map((r) => r.name).join(', ')}.`);
  if (other.length) { const l = line(msg.meas, 'Differs from the usual form: '); for (const p of other) { const a = link(l, p.label, '#'); a.removeAttribute('target'); a.onclick = (e) => { e.preventDefault(); select(p.i); }; l.appendChild(document.createTextNode(' ')); } }
  const c = msg.cred;
  let l = line(c, 'Standard body: '); link(l, 'BodyParts3D 4.0', 'https://lifesciencedb.jp/bp3d/'); l.appendChild(document.createTextNode(', © The Database Center for Life Science, ')); link(l, 'CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/');
  l = line(c, 'Parts it lacks: '); link(l, 'Human Reference Atlas 3D organs, male', 'https://humanatlas.io/3d-reference-library'); l.appendChild(document.createTextNode(' (HuBMAP), CC BY 4.0. Both were re-sorted, fitted and made lighter for the phone.'));
  for (const s of (PERSON ? PERSON.scans : [])) { l = line(c, `Scan ${s.label}: ${s.about || ''} `); if (s.url) { link(l, s.dataset || s.url, s.url); l.appendChild(document.createTextNode(', ' + (s.license || ''))); } if (s.paper) { l.appendChild(document.createTextNode('. ')); link(l, s.paper, s.paper_url); } }
  for (const [name, s] of Object.entries(man.norm_sources)) { l = line(c, 'Normal ranges: '); link(l, name, s.url || ('https://doi.org/' + s.doi)); l.appendChild(document.createTextNode(', ' + s.license)); }
  l = line(c, 'Drawing: three.js, MIT. Mesh unpacking: Google Draco, Apache 2.0.');
  msg.body.scrollTop = 0;
}

/* ---------- gestures: the model zooms, never the page ---------- */
const ptrs = new Map(); let down = null; const SURF = document.body;
SURF.addEventListener('pointerdown', (e) => {
  if (e.target.closest('.suit,#sw,#views,#cuts,#bar,#cap,#dimsOv,[data-own-gestures]')) return;
  SURF.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (ptrs.size === 1) down = { x: e.clientX, y: e.clientY, t: performance.now(), moved: 0 }; else if (down) down.moved = 99;
  tween = null; gesturing = true; requestRender();
});
SURF.addEventListener('pointermove', (e) => {
  const p = ptrs.get(e.pointerId); if (!p) return; const dx = e.clientX - p.x, dy = e.clientY - p.y;
  if (ptrs.size === 1) { if (down) down.moved += Math.abs(dx) + Math.abs(dy); cam.yaw -= dx * 0.008; cam.pitch = Math.max(-1.5708, Math.min(1.5708, cam.pitch + dy * 0.004)); }
  else if (ptrs.size === 2) {
    const [a, b] = [...ptrs.values()]; const d0 = Math.hypot(a.x - b.x, a.y - b.y); p.x = e.clientX; p.y = e.clientY;
    const [c, d] = [...ptrs.values()]; const d1 = Math.hypot(c.x - d.x, c.y - d.y);
    if (d0 > 0) cam.dist = Math.max(90, Math.min(fullView().dist * 1.4, cam.dist * d0 / Math.max(1, d1)));
    const k = cam.dist * 2 * Math.tan(FOV * Math.PI / 360) / winRect().height, cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw);
    cam.tx -= (dx * 0.5) * k * cy; cam.tz += (dx * 0.5) * k * sy; cam.ty += (dy * 0.5) * k; requestRender(); return;
  }
  p.x = e.clientX; p.y = e.clientY; requestRender();
});
function up(e) {
  if (!ptrs.delete(e.pointerId)) return;
  if (down && ptrs.size === 0 && down.moved < 10 && performance.now() - down.t < 450) tap(e.clientX, e.clientY);
  if (ptrs.size === 0) { down = null; gesturing = false; requestRender(); }
}
SURF.addEventListener('pointerup', up); SURF.addEventListener('pointercancel', up);
SURF.addEventListener('wheel', (e) => { if (e.target.closest('#cap,[data-own-gestures]')) return; e.preventDefault(); cam.dist = Math.max(90, Math.min(fullView().dist * 1.4, cam.dist * Math.exp(e.deltaY * 0.0012))); tween = null; requestRender(); }, { passive: false });
for (const ev of ['gesturestart', 'gesturechange', 'gestureend', 'dblclick', 'contextmenu']) document.addEventListener(ev, (e) => e.preventDefault(), { passive: false });
document.addEventListener('touchmove', (e) => { if (!(e.touches.length === 1 && e.target.closest && e.target.closest('#msgb'))) e.preventDefault(); }, { passive: false });

/* ---------- dimension lines (dims.js): where the person differs from the standard, drawn, not listed ---------- */
let dims = null, dimsOn = false, dimsNear = new Set(), dimsRow = null;
const ov = $('dimsOv'), sliceDims = $('slicedims');
let ovKey = '';
function dimsFrame(r) {          // every frame, before the body is drawn: the overlay lies exactly over the body's window
  const k = [r.left, r.top, r.width, r.height].map(Math.round).join();
  if (k !== ovKey) { ovKey = k; Object.assign(ov.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' }); }
  if (r.width > 20 && r.height > 20) dims.update();
}
const keepOff = () => { const b = ov.getBoundingClientRect(); return [...document.querySelectorAll('.sec-rail .sec-h, .sec-cube')].map((e) => e.getBoundingClientRect()).filter((r) => r.width).map((r) => ({ x: r.left - b.left, y: r.top - b.top, w: r.width, h: r.height })); };
// the person's part a measure belongs to: the tapped part itself, or the one that took the tapped standard part's place
function dimsPid(i) {
  if (!dims || i < 0) return null; let p = parts[i];
  if (!p.row) { const id = GONE.get(p.id); p = id ? parts.find((q) => q.id === id) : null; }
  return p && p.row && p.row.use === 'measured' && dims.data.parts[p.pid] ? p.pid : null;
}
function dimsShow() {
  if (!dims) return;
  const pid = sec.S.t > 0 ? null : dimsPid(state.sel);     // while the body is cut the lines are put away
  dimsOn = !!pid; dimsRow = null; sliceDims.textContent = ''; dims.select(pid);
  if (!pid) { dimsNear = new Set(); $('step').hidden = true; $('dimsay').textContent = ''; applyState(); }
}
function dimsChanged(s) {
  dimsOn = !!s.part; dimsNear = new Set(s.near || []);
  const step = $('step'); step.hidden = !s.total || s.pages < 2; step.textContent = `${s.page + 1}/${s.pages}`;
  $('dimsay').textContent = s.info ? [s.info.say, s.info.note].filter(Boolean).join(' ') : '';
  applyState();
}
// the same line on the real picture
function dimsOnSlice(s) {
  sliceDims.textContent = '';
  if (!dimsOn || !s || !s.raw) return;
  const rows = dims.state().rows.filter((r) => r.kind !== 'volume' && dims.sliceFor(r).slice === s.n && (!dimsRow || dimsRow === r));
  const box = $('slice'), px = box.clientWidth / (box.viewBox.baseVal.width || 1);
  for (const r of rows.slice(0, 1)) { const g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); sliceDims.appendChild(g); dims.drawOnSlice(g, s.raw, r, px || 1); }
}
// a label was tapped: the picture that shows it best, and the body turned to face it
function showRow(r) {
  dimsRow = r; dims.solo(r);
  const f = dims.faceOn(r); goTo({ yaw: Math.atan2(f.dir.x, f.dir.z), pitch: Math.asin(Math.max(-0.98, Math.min(0.98, f.dir.y))) }, 500);
  const w = words(r); $('dimsay').textContent = [w.title + (w.from ? ': ' + w.from : ''), 'yours ' + w.you, w.std, w.diff, w.range, w.side].filter(Boolean).map((t) => t.charAt(0).toUpperCase() + t.slice(1)).join('\n');
  if (!curPic || r.kind === 'volume') return;
  const at = dims.sliceFor(r);
  if (at.view) {
    const v = typeof at.view === 'object' ? at.view : (dims.data.views || {})[at.view];
    if (!v) return;
    viewer.still(WHO + '/dims/' + v.file, v.size, 'side view made from the slices');
    const box = $('slice'), g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); sliceDims.textContent = ''; sliceDims.appendChild(g);
    dims.drawOnSlice(g, v, r, box.clientWidth / (box.viewBox.baseVal.width || 1));
  } else viewer.goTo(at.slice);
}
async function startDims() {
  if (!PERSON) return;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x555560, 2.2)); const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(-1, 1, 1); cam3.add(sun); scene.add(cam3);
  try {
    dims = await createDims({ THREE, scene, camera: cam3, renderer, overlay: ov, base: WHO + '/dims/', requestRender, theme: () => theme, occluders: () => [], avoid: keepOff, onPick: showRow, onChange: dimsChanged });
    dims.setMode(state.mode);
  } catch (e) { console.warn('no dimensions for this person: ' + e.message); dims = null; }
}
$('step').addEventListener('click', () => { if (!dims) return; dimsRow = null; dims.step(1); const s = viewer && viewer.current(); if (s) { viewer.goTo(s.n); dimsOnSlice(s); } });

/* ---------- suits and modes: small icons, symbols only ---------- */
const SUITS = ['heart', 'brain', 'muscle', 'lungs', 'wild'];
for (const id of SUITS) {
  const b = document.createElement('button'); b.className = 'suit'; b.dataset.suit = id; b.setAttribute('aria-label', id);
  b.innerHTML = `<i class="ic" style="--m:url(icons/${id}.png)"></i>`;
  b.addEventListener('click', () => {                       // tapping the lit suit again brings everything back
    state.sel = -1; curPic = null; state.suit = state.suit === id ? 'all' : id; idleNote(); dimsShow(); if (sec) sec.setPicked(-1);
    applyState(); goTo({ ...fullView(), yaw: 0.3, pitch: 0.16 }, 450);
  });
  $('suits').appendChild(b);
}
function toast(text) { $('say').textContent = text; }   // no pop-ups: anything to say goes in the caption
const VIEW_NAMES = { compare: 'Comparison with the standard', standard: 'The standard body alone', scan: 'Only what the scans show', images: 'Scan parts with the real slices' };
function setMode(m) {
  if (!VIEW_NAMES[m]) m = 'compare'; state.mode = m;
  if (m === 'compare') for (const p of parts) ensureDiff(p);
  document.querySelectorAll('#views button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === m));
  shutSlice(); planes(m === 'images' || m === 'compare'); if (dims) dims.setMode(m);
  if (state.sel >= 0) { const p = parts[state.sel]; if (m === 'standard' ? !!p.row : m === 'compare' ? (!p.row && (p.replaced || p.absent)) : !(p.row && p.tier > 0)) select(-1); }
  dimsShow(); applyState();
  if (state.ready) { if (state.sel >= 0) select(state.sel); else { idleNote(); goTo({ ...fullView(), yaw: m === 'images' ? 0.5 : 0.45, pitch: m === 'images' ? 0.32 : 0.3 }, 450); } }
}
for (const b of document.querySelectorAll('#views button')) b.addEventListener('click', () => setMode(b.dataset.view));

/* ---------- section: pick an axis, slide ---------- */
const slider = $('cut');
const sectionOn = (on) => { document.body.classList.toggle('secon', on); $('secbtn').setAttribute('aria-pressed', on); };
function paintAxes() { for (const b of document.querySelectorAll('#cuts button[data-dir]')) b.setAttribute('aria-pressed', sec.S.t > 0 && b.dataset.dir === sec.S.dir); slider.value = Math.round(sec.S.t * 1000); }
for (const b of document.querySelectorAll('#cuts button[data-dir]')) b.addEventListener('click', () => {
  shutSlice();
  if (sec.S.t > 0 && sec.S.dir === b.dataset.dir) sec.set({ t: 0 }); else { sec.setDir(b.dataset.dir); sec.set({ t: 0.5 }); }   // tap the lit one again: whole body
  dimsShow(); paintAxes(); if (state.ready && sec.S.t === 0) goTo({ ...fullView() }, 300);
});
$('secbtn').addEventListener('click', () => {
  const on = !document.body.classList.contains('secon'); shutSlice();
  if (on) { sectionOn(true); sec.setDir('front'); sec.set({ t: 0.5 }); } else { sectionOn(false); sec.set({ t: 0 }); goTo({ ...fullView() }, 300); }
  dimsShow(); paintAxes();
});
slider.addEventListener('input', () => { shutSlice(); const was = sec.S.t > 0; sec.set({ t: slider.value / 1000 }); paintAxes(); if (was !== sec.S.t > 0) dimsShow(); });

/* ---------- the real slices standing where they were taken ---------- */
let planeGroup = null, planeNote = '';
const PLANE_F = 'uniform sampler2D map; uniform float k; varying vec2 vU; void main(){ vec4 c = texture2D(map, vU); if (dot(c.rgb, vec3(0.333)) < 0.09) discard; gl_FragColor = vec4(c.rgb, k); }';
function planes(on) {
  if (planeGroup) { planeGroup.visible = on; planeLook(); }
  if (!on || planeGroup || !PERSON) return;
  planeGroup = new THREE.Group(); scene.add(planeGroup);
  const loader = new THREE.TextureLoader(), notes = [];
  for (const scan of PERSON.scans) {
    if (scan.unplaced) { notes.push(`${scan.label}: not placed on the body`); continue; }   // never drawn in a wrong place
    // a short series stands whole; a long one (hundreds of slices) is thinned so the body can still be seen, and stepping goes through every one
    const all = scan.slices, pick = all.length <= 40 ? all : Array.from({ length: 16 }, (_, i) => all[Math.floor((i + 0.5) * all.length / 16)]);
    notes.push(`${pick.length} of ${all.length} slices`);
    for (const s of pick) {
      const [w, h] = s.size, at = (x, y) => [0, 1, 2].map((k) => s.o[k] + s.u[k] * x + s.v[k] * y);
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute([...at(0, 0), ...at(w, 0), ...at(0, h), ...at(w, h)], 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 0, 0, 1, 0], 2)); g.setIndex([0, 2, 1, 1, 2, 3]);
      const tex = loader.load(s.url, () => requestRender()); tex.colorSpace = THREE.NoColorSpace;
      const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { map: { value: tex }, k: { value: 0.5 } }, vertexShader: 'varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: PLANE_F, transparent: true, depthWrite: false, side: THREE.DoubleSide }));
      m.userData = { s, scan }; m.frustumCulled = false; planeGroup.add(m);
    }
  }
  planeNote = notes.join(', ') + '. Tap one to open it';
  planeLook();
}
// in the comparison the slices are thin and see-through, over the body, so the body still reads; alone with the scans they are solid in place
function planeLook() {
  const thin = state.mode !== 'images';
  for (const m of planeGroup.children) { m.material.uniforms.k.value = thin ? 0.24 : 0.5; m.material.depthTest = !thin; m.renderOrder = thin ? 12 : 3; }
  requestRender();
}
// the slice under a finger: only where its picture shows something
const darkC = document.createElement('canvas').getContext('2d', { willReadFrequently: true }); darkC.canvas.width = darkC.canvas.height = 1;
function planeAt(x, y) {
  if (!planeGroup || !planeGroup.visible || !inWin(x, y)) return null;
  rayAt(x, y);
  for (const hit of ray.intersectObjects(planeGroup.children, false)) {
    const im = hit.object.material.uniforms.map.value.image; if (!im || !hit.uv) continue;
    darkC.drawImage(im, hit.uv.x * (im.width - 1), (1 - hit.uv.y) * (im.height - 1), 1, 1, 0, 0, 1, 1);
    const d = darkC.getImageData(0, 0, 1, 1).data; if ((d[0] + d[1] + d[2]) / 765 >= 0.09) return hit;
  }
  return null;
}
$('sw').addEventListener('click', () => { theme = theme === 'dark' ? 'paper' : 'dark'; localStorage.setItem('ace-theme', theme); applyTheme(); });
$('close').addEventListener('click', () => select(-1));

/* ---------- start ---------- */
function battery() {
  if (qs.get('low')) return;
  if (navigator.connection && navigator.connection.saveData) state.lowPower = true;
  if (navigator.getBattery) navigator.getBattery().then(b => { const f = () => { const low = !b.charging && b.level <= 0.2; if (low !== state.lowPower) { state.lowPower = low; setDpr(); requestRender(); } }; f(); b.addEventListener('levelchange', f); b.addEventListener('chargingchange', f); }).catch(() => {});
}
async function start() {
  setDpr(); battery();
  if ('serviceWorker' in navigator && location.protocol.startsWith('http') && !qs.get('nosw')) navigator.serviceWorker.register('sw.js').catch(() => {});
  try { await load(); } catch (e) { toast('Could not load the body data.'); console.error(e); return; }
  ring = makeRing();
  viewer = makeViewer({ box: $('slice'), img: $('sliceimg'), path: $('sliceline'), halo: $('slicehalo'), others: $('sliceothers'), counter: $('count'), prev: $('prev'), next: $('next'), zoomBtn: $('zoom'),
    onSlice: () => {}, onTap: () => {} });
  const hasSkin = parts.some((p) => p.layer === 'skin');
  const host = { cam, requestRender, goTo, fullView, winRect, fit: (w, h) => { const r = winRect(); return fitDist(w, h, r.width / r.height); }, theme: () => THEME[theme], setLite: () => { setDpr(); requestRender(); },
    fitCut: (d) => { const r = winRect(), a = r.width / r.height, sz = bodyBox.getSize(new THREE.Vector3()); return d === 'across' ? fitDist(sz.x * 0.72, sz.z, a) : d === 'side' ? fitDist(sz.z * 1.4, sz.y, a) : fullView().dist; } };
  host.shown = (i) => stateData[i * 4] > 0.01;
  sec = createSection({ THREE, scene, camera: cam3, mesh, mats, parts, faceToPart, host, peel: 2, hasSkin, ownCut: true });   // starts at muscle; the handle goes up to fat and skin
  window.__sec = sec;
  applyTheme(); setMode(qs.get('mode') || 'compare'); Object.assign(cam, fullView(), { yaw: 0.45, pitch: 0.3 }); idleNote();
  addEventListener('resize', layout);
  new ResizeObserver(() => { if (!tween && !SL && !(sec.S.t > 0)) Object.assign(cam, state.sel < 0 ? fullView() : partView(parts[state.sel])); requestRender(); }).observe($('wins'));
  addEventListener('resize', requestRender);
  layout();
  if (qs.get('view')) view(qs.get('view'));
  await startDims();
  draw();
  state.ready = true; state.readyMs = Math.round(performance.now()); requestRender();
}
function project(l) {
  const p = parts.find(q => q.label === l || q.id === l); if (!p) return null; placeCam(); const r = winRect();
  let best = 0, bd = 1e9; for (let j = 0; j < p.samp.length; j += 3) { const dx = p.samp[j] - p.centre[0], dy = p.samp[j + 1] - p.centre[1], dz = p.samp[j + 2] - p.centre[2]; const d = dx * dx + dy * dy + dz * dz; if (d < bd) { bd = d; best = j; } }
  v3.set(p.samp[best], p.samp[best + 1], p.samp[best + 2]).project(cam3); return [(v3.x * .5 + .5) * r.width + r.left, (-v3.y * .5 + .5) * r.height + r.top];
}
const VIEWS = { front: 0, back: Math.PI, left: Math.PI / 2, right: -Math.PI / 2 };
function view(name, pitch = 0) { tween = null; const yaw = typeof name === 'number' ? name : (VIEWS[name] || 0); Object.assign(cam, fullView(), { yaw, pitch, shift: 0 }); requestRender(); }

window.__aceRender = () => { draw(); };
window.__aceTheme = (t) => { theme = t; applyTheme(); };
window.__aceTest = { dimsOn: () => dimsOn, planes: () => planeGroup, visible: (i) => visible(i), view, ring: () => ring, only: (l) => { state.only = l; applyState(); }, setMode, project, select, tap, pick, about, parts: () => parts, person: () => PERSON, cam, fullView, draw: () => draw(), partCount: () => N, setSuit: (s) => { state.suit = s; applyState(); }, pictureOf: (i) => slicesFor(parts[i]) };
start();

/* a tap on the body is used up by the body: the window that opens may move a slider or button under the finger,
   and the browser's late click would press it */
SURF.addEventListener('touchend', (e) => {
  if (!e.target.closest('button,input,a,label,.suit,.sec-ui,#bar,#cap,#views,#cuts,#dimsOv,[data-own-gestures]')) e.preventDefault();
}, { passive: false });

/* ---------- a tapped slice: two ways to look at it, both inside the 3D scene ----------
   '3d'      that slice alone, bright, standing where it was taken in the body
   'section' the body cut at its plane, the real picture on the cut face, seen straight on; flip for the other side */
let SL = null, soloMesh = null, slTimer = 0, slTurn = 0;
const SL_CACHE = new Map();
const slCss = document.createElement('style');
slCss.textContent = `.slmark{position:fixed;z-index:3;font:700 17px system-ui,sans-serif;color:#ffd400;text-shadow:0 0 3px #000,0 0 3px #000;pointer-events:none}`;
document.head.appendChild(slCss);
const marks = [0, 1, 2].map(() => { const m = document.createElement('div'); m.className = 'slmark'; m.hidden = true; document.body.appendChild(m); return m; });
const slAt = () => SL.list[SL.i];
function slData() {
  const s = slAt(), k = `${SL.scan.label}|${s.n}`;
  if (!SL_CACHE.has(k)) SL_CACHE.set(k, sectionSlice(s, SL.scan));
  return SL_CACHE.get(k);
}
function enterSlice(scan, n, picked) {
  const list = [...scan.slices].sort((a, b) => a.n - b.n);
  SL = { scan, list, i: Math.max(0, list.findIndex((s) => s.n === n)), mode: '3d', flip: false, pick: picked >= 0 ? picked : -1 };
  $('slrange').max = list.length - 1; document.body.classList.remove('secon'); $('secbtn').setAttribute('aria-pressed', 'false');
  if (sec && sec.S.t > 0) sec.set({ t: 0 });
  slShow(picked < 0);
}
// a tapped part is drawn pulled toward the eye so it shows through the body; on a cut face that would lay it over the picture
const forward = (on) => { mesh.material.uniforms.uBias.value = on ? 420 : 0; requestRender(); };
function exitSlice() {
  if (!SL) return; forward(true); SL = null; slTurn++; clearInterval(slTimer); marks.forEach((m) => (m.hidden = true)); document.body.classList.remove('insection'); $('slref').textContent = '';
  if (soloMesh) soloMesh.visible = false;
  if (sec) { sec.closeSlice(); sec.S.flip = false; sec.setPicked(-1); sec.set({ t: 0 }); sec.setSlices([]); }
  if (state.mode === 'images' || state.mode === 'compare') planes(true);
  requestRender();
}
const slImage = (sl) => sl.img ? Promise.resolve(sl.img) : new Promise((res, rej) => { const im = new Image(); im.onload = () => { sl.img = im; res(im); }; im.onerror = rej; im.src = sl.url; });
async function slSolo(sl, t) {
  await slImage(sl); if (t !== slTurn) return;
  const cv = document.createElement('canvas'); cv.width = sl.img.naturalWidth; cv.height = sl.img.naturalHeight;
  const g = cv.getContext('2d'); g.drawImage(sl.img, 0, 0); g.lineCap = 'round';
  const id = SL.pick >= 0 ? parts[SL.pick].id : null;
  for (const [k, segs] of Object.entries(sl.outlines || {})) {
    g.strokeStyle = k === id ? '#ffffff' : '#ffc15a'; g.lineWidth = Math.max(1, cv.width / (k === id ? 150 : 420)); g.beginPath();
    for (const q of segs) { g.moveTo(q[0], q[1]); g.lineTo(q[2], q[3]); } g.stroke();
  }
  if (!soloMesh) {
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(12), 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 0, 0, 1, 0], 2)); geo.setIndex([0, 2, 1, 1, 2, 3]);
    soloMesh = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms: { map: { value: null } }, vertexShader: 'varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: 'uniform sampler2D map; varying vec2 vU; void main(){ vec4 c = texture2D(map, vU); if (dot(c.rgb, vec3(0.333)) < 0.09) discard; gl_FragColor = vec4(c.rgb, 0.92); }', transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }));
    soloMesh.frustumCulled = false; soloMesh.renderOrder = 15; scene.add(soloMesh);
  }
  soloMesh.geometry.attributes.position.array.set(sl.corners.flat()); soloMesh.geometry.attributes.position.needsUpdate = true;
  const old = soloMesh.material.uniforms.map.value; if (old) old.dispose();
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.NoColorSpace; soloMesh.material.uniforms.map.value = tex; soloMesh.visible = true; requestRender();
}
// turn the body to the slice. section: straight on, filling the screen. 3d: keep the person's view unless the slice would be seen edge on
function slAim() {
  const sl = slData(), r = winRect();
  if (SL.mode === 'section') {
    const mid = [0, 1, 2].map((k) => (sl.corners[1][k] + sl.corners[2][k]) / 2);
    const d = sec.dir();
    goTo({ ...fullView(), tx: mid[0], ty: mid[1], tz: mid[2], yaw: d.yaw, pitch: d.pitch, dist: fitDist(sl.size[0] * 0.78, sl.size[1] * 0.78, r.width / r.height), shift: 0 }, 420);
  } else {
    let yaw = cam.yaw, pitch = cam.pitch;
    if (sl.dir === 'across' && Math.abs(pitch) < 0.35) pitch = 0.45;
    if (sl.dir === 'front' && Math.abs(Math.cos(yaw)) < 0.35) yaw = 0.4;
    if (sl.dir === 'side' && Math.abs(Math.sin(yaw)) < 0.35) yaw = 0.9;
    goTo({ ...fullView(), yaw, pitch }, 420);
  }
}
async function slShow(aim) {
  if (!SL) return; const t = ++slTurn, sl = slData();
  if (planeGroup) planeGroup.visible = false;
  $('slrange').value = SL.i; $('slprev').disabled = SL.i === 0; $('slnext').disabled = SL.i === SL.list.length - 1;
  const cutting = SL.mode === 'section'; document.body.classList.toggle('insection', cutting);
  forward(!cutting);
  clearInterval(slTimer); if (cutting) slTimer = setInterval(slLabels, 120); else marks.forEach((m) => (m.hidden = true));
  const s = slAt();
  $('slref').textContent = `${SL.scan.label}${SL.scan.example ? ' (example)' : ''} · slice ${s.n} of ${SL.scan.of || SL.list.length} · ${SL.scan.date || 'date not published'}`;
  if (SL.mode === '3d') {
    sec.closeSlice(); sec.S.flip = false; sec.set({ t: 0 }); if (aim) slAim(); await slSolo(sl, t);
  } else {
    if (soloMesh) soloMesh.visible = false;
    sec.S.flip = SL.flip; sec.setSlices([sl]); sec.setPicked(SL.pick); await sec.openSlice(sl, true); if (t !== slTurn) return; dimsShow(); if (aim) slAim();
  }
  if (cutting) slLabels(); requestRender();
}
// in the cut: which side is being looked at, and left / right on the screen, written in the 3D itself from where the camera stands now
function slLabels() {
  if (!SL || SL.mode !== 'section') return;
  const c = Math.cos(cam.yaw), s = Math.sin(cam.yaw), p = cam.pitch;
  const side = p > 0.9 ? 'from above' : p < -0.9 ? 'from below' : Math.abs(c) >= Math.abs(s) ? (c > 0 ? 'from the front' : 'from behind') : (s > 0 ? 'from their left' : 'from their right');
  const pair = c > 0.5 ? ['R', 'L'] : c < -0.5 ? ['L', 'R'] : -s > 0 ? ['back', 'front'] : ['front', 'back'];
  const r = winRect(), y = r.top + r.height * 0.5 - 10;
  marks[2].hidden = false; marks[2].textContent = 'Seen ' + side; Object.assign(marks[2].style, { left: r.left + 10 + 'px', top: r.top + 6 + 'px' });
  marks.slice(0, 2).forEach((m, k) => { m.hidden = false; m.textContent = pair[k]; m.style.top = y + 'px'; m.style.left = k ? '' : r.left + 8 + 'px'; m.style.right = k ? innerWidth - r.right + 8 + 'px' : ''; });
}
// the part under a finger on the picture: inside its cut outline (the smallest one that holds the point), else an edge right beside it
function slHit(x, y) {
  const sl = slData(); if (!sl.img) return null;
  rayAt(x, y);
  const [p0, p1, p2] = sl.corners.map((q) => new THREE.Vector3(...q)), u = p1.clone().sub(p0), v = p2.clone().sub(p0), n = u.clone().cross(v).normalize();
  const k = ray.ray.direction.dot(n); if (Math.abs(k) < 0.05) return null;
  const q = ray.ray.at(p0.clone().sub(ray.ray.origin).dot(n) / k, new THREE.Vector3()).sub(p0);
  const fx = q.dot(u) / u.lengthSq(), fy = q.dot(v) / v.lengthSq(); if (fx < 0 || fx > 1 || fy < 0 || fy > 1) return null;
  const px = fx * sl.img.naturalWidth, py = fy * sl.img.naturalHeight;
  let inside = null, area = 1e18, near = null, nd = 7;
  for (const [id, segs] of Object.entries(sl.outlines || {})) {
    let n2 = 0, x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (const [ax, ay, bx, by] of segs) {
      if ((ay > py) !== (by > py) && px < ax + (py - ay) / (by - ay) * (bx - ax)) n2++;
      x0 = Math.min(x0, ax); x1 = Math.max(x1, ax); y0 = Math.min(y0, ay); y1 = Math.max(y1, ay);
      const d = Math.hypot(px - ax, py - ay); if (d < nd) { nd = d; near = id; }
    }
    if (n2 % 2 && (x1 - x0) * (y1 - y0) < area) { area = (x1 - x0) * (y1 - y0); inside = id; }
  }
  return { id: inside || near, px, py };
}
function slTap(x, y) {
  if (!SL || !inWin(x, y)) return false;
  const h = slHit(x, y); if (!h) return SL.mode === 'section';
  const p = h.id && parts.find((q) => q.id === h.id), keepAt = SL.i;
  if (!p) return SL.mode === 'section';
  select(p.i); if (SL) { SL.i = keepAt; SL.mode = 'section'; slShow(false); } return true;
}
const slStep = (i) => { if (!SL) return; SL.i = Math.max(0, Math.min(SL.list.length - 1, i)); slShow(false); if (SL.mode === 'section') slAim(); };
$('slprev').addEventListener('click', () => slStep(SL.i - 1));
$('slnext').addEventListener('click', () => slStep(SL.i + 1));
$('slrange').addEventListener('input', () => slStep(+$('slrange').value));
$('slflip').addEventListener('click', () => { SL.flip = !SL.flip; slShow(true); });

/* ---------- the whole navigation: tap = select, tap again = into its slice, tap empty space = one step back ---------- */
function back() {
  if (SL && SL.mode === 'section') { SL.mode = '3d'; SL.flip = false; const i = state.sel; if (i >= 0) { exitSlice(); select(i); } else { slShow(true); } return; }
  if (state.sel >= 0 || SL) select(-1);
}
const intoSlice = () => { SL.mode = 'section'; SL.flip = false; slShow(true); };
function tap(x, y) {
  if (SL && SL.mode === 'section') { if (!slTap(x, y)) back(); else if (!slHit(x, y) || !slHit(x, y).id) back(); return; }
  if (!inWin(x, y)) return;
  const i = pick(x, y);
  if (state.sel >= 0) {
    if (hitsAt(x, y).includes(state.sel) && SL) return intoSlice();
    if (i === state.sel) return;                     // a standard part has no slice behind it: nothing more to go into
    if (i >= 0) return select(i);
    if (SL && slHit(x, y)) return intoSlice();
    return back();
  }
  if (SL && slHit(x, y)) return intoSlice();         // a slice already lit: tap it again
  if (i >= 0) return select(i);
  const hit = planeAt(x, y);
  if (hit) { const { s, scan } = hit.object.userData; return enterSlice(scan, s.n, -1); }
  back();
}
/* the name stands beside the lit part, joined to it by a thin line */
const lead = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
lead.id = 'lead'; lead.innerHTML = '<line/><circle r="3"/><text/>'; document.body.appendChild(lead);
const leadV = new THREE.Vector3(); let leadFor = -1, leadAt = null;
function leadFrame(r) {
  const p = state.sel >= 0 ? parts[state.sel] : null;
  if (!p) { lead.style.display = 'none'; return; }
  if (leadFor !== p.i) {   // the point of the part nearest its middle, so the line lands on it
    let best = 0, bd = 1e18; for (let j = 0; j < p.samp.length; j += 3) { const d = (p.samp[j] - p.centre[0]) ** 2 + (p.samp[j + 1] - p.centre[1]) ** 2 + (p.samp[j + 2] - p.centre[2]) ** 2; if (d < bd) { bd = d; best = j; } }
    leadFor = p.i; leadAt = [p.samp[best], p.samp[best + 1], p.samp[best + 2]];
  }
  leadV.set(...leadAt).project(cam3);
  const x = (leadV.x * 0.5 + 0.5) * r.width, y = (-leadV.y * 0.5 + 0.5) * r.height;
  if (x < 0 || y < 0 || x > r.width || y > r.height) { lead.style.display = 'none'; return; }
  lead.style.display = ''; Object.assign(lead.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' });
  const [ln, dot, text] = lead.children, name = pretty(p.label), right = x < r.width / 2;
  text.textContent = name.length > 30 ? name.slice(0, 29) + '…' : name;
  const ty = dimsOn || (SL && SL.mode === 'section') ? (SL && SL.mode === 'section' ? 44 : 20) : Math.max(18, Math.min(r.height - 10, y - 46)), tx = right ? r.width - 8 : 8;
  text.setAttribute('x', tx); text.setAttribute('y', ty); text.setAttribute('text-anchor', right ? 'end' : 'start');
  const w = text.getComputedTextLength(), ex = right ? tx - w - 4 : tx + w + 4;
  ln.setAttribute('x1', x); ln.setAttribute('y1', y); ln.setAttribute('x2', ex); ln.setAttribute('y2', ty - 5);
  dot.setAttribute('cx', x); dot.setAttribute('cy', y);
}
window.__slice = () => SL && { mode: SL.mode, flip: SL.flip, n: SL.list[SL.i].n, of: SL.list.length, pick: SL.pick, t: sec.S.t, solo: !!(soloMesh && soloMesh.visible), outlines: Object.keys(slData().outlines || {}) };
