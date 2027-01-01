// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// The loader. Two inputs, nothing else: std/ (the standard body, the same for everyone) and ONE person folder by the contract:
//   parts.glb   Draco mesh, one node per part "id_name", mm, origin at the C3 vertebra centre, x to the person's left, y back, z up
//   parts.json  one row per part: id, name, system, state (scan|partial|standard|different|absent), method, error_mm, source, text  (stands, twin, color are optional)
//               absent = this person does not have it: no shape, and the standard's is NOT put in its place. different = theirs, unusual.
//   scans.json  plus slices/: real slice pictures with the 3D place of each slice (see README-PERSON.md)
// Swap the folder and it is another person. Nothing in here names a person or a scan.
// The app draws in its own axes (x left, y up, z front): app = (x, z, -y) of the contract.
export const toApp = (p) => [p[0], p[2], -p[1]];

async function need(url, type) {
  const r = await fetch(url); if (!r.ok) throw new Error(url + ' ' + r.status);
  return type === 'json' ? r.json() : r.arrayBuffer();
}
export async function loadStd(base) {
  const [meta, raw] = await Promise.all([need(base + 'std.json', 'json'), need(base + 'std.bin.gz')]);
  let buf = raw;
  const head = new Uint8Array(raw, 0, 2);
  if (head[0] === 0x1f && head[1] === 0x8b) buf = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const q = new Int16Array(buf, 0, meta.nv * 3), pos = new Float32Array(meta.nv * 3);
  for (let i = 0; i < pos.length; i++) pos[i] = q[i] / 10;
  return { meta, parts: meta.parts, pos, idx: new Uint16Array(buf, meta.ni_off, meta.ni), ao: new Uint8Array(buf, meta.ao_off, meta.nv) };
}

let draco = null;
function dracoModule() {
  if (draco) return draco;
  return (draco = new Promise((res, rej) => {
    const s = document.createElement('script'); s.src = 'lib/draco/draco_wasm_wrapper.js'; s.onerror = () => rej(new Error('draco'));
    s.onload = async () => {
      try { const wasmBinary = await need('lib/draco/draco_decoder.wasm'); window.DracoDecoderModule({ wasmBinary, onModuleLoaded: (m) => res({ m }) }); } catch (e) { rej(e); }
    };
    document.head.appendChild(s);
  }));
}
function decode(m, bytes, posId) {
  const dec = new m.Decoder(), db = new m.DecoderBuffer(), mesh = new m.Mesh();
  db.Init(new Int8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength), bytes.byteLength);
  const ok = dec.DecodeBufferToMesh(db, mesh); if (!ok.ok()) throw new Error('draco: ' + ok.error_msg());
  const nv = mesh.num_points(), nf = mesh.num_faces();
  const attr = dec.GetAttributeByUniqueId(mesh, posId);
  const a = m._malloc(nv * 12); dec.GetAttributeDataArrayForAllPoints(mesh, attr, m.DT_FLOAT32, nv * 12, a);
  const pos = new Float32Array(m.HEAPF32.buffer, a, nv * 3).slice(); m._free(a);
  const b = m._malloc(nf * 12); dec.GetTrianglesUInt32Array(mesh, nf * 12, b);
  const idx = new Uint32Array(m.HEAPF32.buffer, b, nf * 3).slice(); m._free(b);
  m.destroy(mesh); m.destroy(db); m.destroy(dec);
  return { pos, idx };
}

// -> Map node name -> {pos (app axes), idx}
export async function readGlb(THREE, buf) {
  const dv = new DataView(buf); if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('parts.glb is not a GLB');
  const jl = dv.getUint32(12, true), g = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, jl))), bin = 20 + jl + 8;
  const view = (i) => { const v = g.bufferViews[i]; return new Uint8Array(buf, bin + (v.byteOffset || 0), v.byteLength); };
  const COMP = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
  const accessor = (i, width) => {
    const a = g.accessors[i], v = g.bufferViews[a.bufferView], T = COMP[a.componentType];
    const off = bin + (v.byteOffset || 0) + (a.byteOffset || 0), stride = v.byteStride || width * T.BYTES_PER_ELEMENT;
    const out = new T(a.count * width), d = new DataView(buf), get = { 5121: 'getUint8', 5123: 'getUint16', 5125: 'getUint32', 5126: 'getFloat32' }[a.componentType];
    for (let k = 0; k < a.count; k++) for (let c = 0; c < width; c++) out[k * width + c] = d[get](off + k * stride + c * T.BYTES_PER_ELEMENT, true);
    return out;
  };
  const isDraco = (g.extensionsUsed || []).includes('KHR_draco_mesh_compression');
  const mod = isDraco ? (await dracoModule()).m : null;
  const out = new Map(), v3 = new THREE.Vector3();
  const walk = (ni, parent) => {
    const n = g.nodes[ni], local = new THREE.Matrix4();
    if (n.matrix) local.fromArray(n.matrix);
    else local.compose(new THREE.Vector3(...(n.translation || [0, 0, 0])), new THREE.Quaternion(...(n.rotation || [0, 0, 0, 1])), new THREE.Vector3(...(n.scale || [1, 1, 1])));
    const world = parent.clone().multiply(local);
    if (n.mesh != null) {
      const prims = g.meshes[n.mesh].primitives.map((p) => {
        const e = p.extensions && p.extensions.KHR_draco_mesh_compression;
        const r = e ? decode(mod, view(e.bufferView), e.attributes.POSITION) : { pos: accessor(p.attributes.POSITION, 3), idx: Uint32Array.from(accessor(p.indices, 1)) };
        for (let k = 0; k < r.pos.length; k += 3) {
          v3.set(r.pos[k], r.pos[k + 1], r.pos[k + 2]).applyMatrix4(world);
          r.pos[k] = v3.x; r.pos[k + 1] = v3.z; r.pos[k + 2] = -v3.y;
        }
        return r;
      });
      let nv = 0, ni2 = 0; for (const r of prims) { nv += r.pos.length / 3; ni2 += r.idx.length; }
      const pos = new Float32Array(nv * 3), idx = new Uint32Array(ni2); let v = 0, f = 0;
      for (const r of prims) { pos.set(r.pos, v * 3); for (let k = 0; k < r.idx.length; k++) idx[f + k] = r.idx[k] + v; v += r.pos.length / 3; f += r.idx.length; }
      out.set(n.name || g.meshes[n.mesh].name || String(ni), { pos, idx });
    }
    for (const c of n.children || []) walk(c, world);
  };
  for (const r of g.scenes[g.scene || 0].nodes) walk(r, new THREE.Matrix4());
  return out;
}

export async function loadPerson(THREE, base) {
  const [rows, glb, scans] = await Promise.all([need(base + 'parts.json', 'json'), need(base + 'parts.glb'), need(base + 'scans.json', 'json').catch(() => ({ scans: [] }))]);
  const meshes = await readGlb(THREE, glb), missing = [], out = [], absent = [];
  const names = [...meshes.keys()];
  for (const r of (Array.isArray(rows) ? rows : rows.parts)) {
    const id = String(r.id);
    if (r.state === 'absent') { absent.push(r); continue; }
    const name = meshes.has(`${id}_${r.name}`) ? `${id}_${r.name}` : (meshes.has(id) ? id : names.find((n) => n.startsWith(id + '_')));
    if (!name) { missing.push(id); continue; }
    out.push({ row: r, mesh: meshes.get(name) });
  }
  if (missing.length) console.warn('person: no shape in parts.glb for ' + missing.join(', '));
  let list = scans.scans || [];
  if (!list.length && scans.slices) list = [planeForm(scans, out)];
  return { base, parts: out, absent, missing, scans: list.map((s) => scanOf(base, s)) };
}

// the second way slices are written: {kind, slices: [{file, plane: 'axial', z_mm, mm_per_px, origin_mm: [x, y], image_px}]}
function planeForm(scans, parts) {
  const src = (parts.find((x) => x.row.source && x.row.source.scan) || { row: { source: {} } }).row.source;
  const slices = scans.slices.filter((x) => x.u || x.plane === 'axial').map((x) => x.u ? x : ({ file: x.file, origin: [x.origin_mm[0], x.origin_mm[1], x.z_mm], u: [x.mm_per_px, 0, 0], v: [0, x.mm_per_px, 0], size: x.image_px }))
    .sort((a, b) => a.origin[2] - b.origin[2]).map((x, k) => Object.assign(x, { n: k + 1 }));
  return { label: src.scan || 'scan', series: src.series || null, date: null, about: scans.kind || '', example: /example|public/i.test(scans.kind || ''), slices };
}

// a part named the way segmentation tools name it (kidney_right, vertebrae_T8, rib_left_7) -> the standard parts it is
const NTH = ['', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth'];
const plain = (s) => s.toLowerCase().replace(/[^a-z]+/g, ' ').trim();
export function standardFor(name, std) {
  const byName = (re) => std.filter((p) => re.test(plain(p.label))).map((p) => p.id);
  const n = String(name).toLowerCase(), side = (/(?:^|_)(left|right)(?:_|$)/.exec(n) || [])[1] || '';
  const base = n.replace(/(^|_)(left|right)(?=_|$)/, '').replace(/^_/, ''), S = side ? side + ' ' : '';
  let m;
  if ((m = /^vertebrae_([ctl])(\d+)$/.exec(base))) return byName(new RegExp(`^${NTH[+m[2]]} ${{ c: 'cervical', t: 'thoracic', l: 'lumbar' }[m[1]]} vertebra$`));
  if (base === 'vertebrae_c1') return byName(/^atlas$/);
  if ((m = /^rib_?(\d+)$/.exec(base))) return byName(new RegExp(`^${S}${NTH[+m[1]]} rib$`));
  const special = { liver: /(lobe|segment) of liver$|^liver$/, small_bowel: /part of (jejunum|ileum)$/, colon: /^(ascending|transverse|descending|sigmoid) colon$|^(caecum|cecum)$|^rectum$/,
    portal_vein_and_splenic_vein: /portal vein|splenic vein/, hip: new RegExp(`^${S}hip bone$`), iliopsoas: new RegExp(`^${S}(psoas major|iliacus)$`),
    autochthon: new RegExp(`^${S}(iliocostalis|longissimus|spinalis|semispinalis)\\b`), lung_upper_lobe: new RegExp(`upper lobe of ${S}lung|^${S}.*upper lobe`), lung_lower_lobe: new RegExp(`lower lobe of ${S}lung|^${S}.*lower lobe`),
    iliac_artery: new RegExp(`^${S}(common|external|internal) iliac artery$`), iliac_vena: new RegExp(`^${S}(common|external|internal) iliac vein$`), brain: /gyrus|lobule$|cerebell|pons$|medulla oblongata|midbrain|thalamus/, spinal_cord: /spinal cord|cord segment|segment of.*cord/ };
  if (special[base]) return byName(special[base]);
  const words = base.replace(/_/g, ' ').replace('clavicula', 'clavicle').replace(' vena', ' vein');
  return byName(new RegExp(`^${S}${plain(words)}$`));
}

// slices: place of pixel (0,0)'s corner, and the step of one pixel along the columns (u) and down the rows (v), contract mm
function scanOf(base, s) {
  const slices = (s.slices || []).map((x, k) => {
    const o = toApp(x.origin), u = toApp(x.u), v = toApp(x.v);
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    const len = Math.hypot(...n); for (let a = 0; a < 3; a++) n[a] /= len;
    const big = [0, 1, 2].reduce((b, a) => (Math.abs(n[a]) > Math.abs(n[b]) ? a : b), 0);
    if (n[big] < 0) for (let a = 0; a < 3; a++) n[a] = -n[a];
    return { k, n: x.n || k + 1, o, u, v, normal: n, axis: big, d: o[0] * n[0] + o[1] * n[1] + o[2] * n[2], size: x.size, raw: x, url: base + x.file, url_bone: x.file_bone ? base + x.file_bone : null };
  });
  return Object.assign({}, s, { slices, of: s.of || slices.length });
}
