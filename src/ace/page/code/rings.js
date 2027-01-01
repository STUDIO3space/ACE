/* © 2026 Jamie Moshe Straz, AIA / Studio 3.
   The left "only the scanned parts" button steps through three looks (Jamie, Dec 31 2026): merged parts (as before), the data points of the scan
   (table point of the run, as they are), the rough mesh (those points simply joined to their neighbours, steps kept, not smoothed).
   Nothing is read until the button is first pressed; the page opens as fast as before. The points are drawn on a canvas of their own over the 3D canvas
   (the page program is not touched). Same frame as the body: the run's (x, y, z up) is the page's (x, z, -y). */
(function () {
  var D = document, btn = null, A = null, look = 0, data = null, loading = null, gl = null, cv = null, word = null, drawn = false;
  var NAMES = ['Merged', 'Data points', 'Rough mesh'];
  var STYLE = '#ringsgl{position:absolute;inset:0;width:100%;height:calc(100% + var(--dash) + var(--low));display:none;pointer-events:none}' +
    '#lookword{position:absolute;z-index:2;pointer-events:none;font-weight:600;color:var(--txt);text-shadow:0 0 4px var(--bg),0 0 4px var(--bg);right:14px;top:calc(var(--sat) + 14px);max-width:34vw;text-align:right;font-size:13px}' +
    'body.clean #lookword{visibility:hidden}';

  function ready() { return window.__ace && __ace.renderer && __ace.camera && __ace.body && __ace.state; }

  /* ---------- reading the file ---------- */
  function load() {
    if (loading) return loading;
    var base = (window.ACE_PERSON || 'person') + '/rings.bin.gz';
    loading = fetch(base).then(function (r) { if (!r.ok) throw new Error('no ' + base); return new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(); }).then(function (buf) {
      var hl = new Uint32Array(buf, 0, 1)[0], head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl))), o = 4 + hl, q = 1 / head.q;
      var groups = [], total = 0, parts = head.parts;
      parts.forEach(function (p) { p.groups.forEach(function (g) { g.part = p; g.start = total; total += g.n; groups.push(g); }); });
      var pos = new Float32Array(total * 3), slice = new Uint16Array(total);
      groups.forEach(function (g) {
        var n = g.n, s = new Uint16Array(buf, o, n); o += n * 2;
        var dx = new Int16Array(buf, o, n); o += n * 2; var dy = new Int16Array(buf, o, n); o += n * 2; var dz = new Int16Array(buf, o, n); o += n * 2;
        var x = 0, y = 0, z = 0, k = g.start;
        for (var i = 0; i < n; i++, k++) { x += dx[i]; y += dy[i]; z += dz[i]; pos[k * 3] = x * q; pos[k * 3 + 1] = z * q; pos[k * 3 + 2] = -y * q; slice[k] = s[i]; }
        var sc = head.scans[g.scan] || {}; g.pixel = sc.pixel || 1.3; g.spacing = sc.spacing || 3;
      });
      data = { head: head, parts: parts, groups: groups, pos: pos, slice: slice, total: total, idx: null, ranges: null, meshState: 0 };
      return data;
    });
    loading.catch(function (e) { console.warn('data points not read: ' + e.message); });
    return loading;
  }

  /* ---------- the rough mesh: a worker joins the points ---------- */
  var WORKER = '(' + function () {
    self.onmessage = function (m) {
      var pos = m.data.pos, sl = m.data.slice, G = m.data.groups, out = new Uint32Array(1 << 20), n = 0, ranges = [];
      function add(a, b, c) { if (n + 3 > out.length) { var o2 = new Uint32Array(out.length * 2); o2.set(out); out = o2; } out[n++] = a; out[n++] = b; out[n++] = c; }
      for (var gi = 0; gi < G.length; gi++) {
        var g = G[gi], a = g.start, b = a + g.n, thr = 2.6 * g.pixel, T = g.spacing + 2.5 * g.pixel, n0 = n;
        var d2 = function (i, j) { var x = pos[i * 3] - pos[j * 3], y = pos[i * 3 + 1] - pos[j * 3 + 1], z = pos[i * 3 + 2] - pos[j * 3 + 2]; return x * x + y * y + z * z; };
        var runs = [], r0 = a;
        for (var i = a + 1; i <= b; i++) if (i === b || sl[i] !== sl[r0]) { runs.push([r0, i]); r0 = i; }
        for (var r = 0; r < runs.length; r++) {
          var s = runs[r][0], e = runs[r][1];
          // the links along the slice: neighbours in the order the points come, a loop closed when its end lies by its start
          var link = new Uint8Array(e - s), ls = s;
          for (var i = s; i < e; i++) {
            var last = i === e - 1 || d2(i, i + 1) > thr * thr;
            if (!last) link[i - s] = 1;
            else { if (i - ls >= 2 && d2(i, ls) <= thr * thr) { link[i - s] = 2; } ls = i + 1; }
          }
          if (r + 1 >= runs.length || sl[runs[r + 1][0]] !== sl[s] + 1) continue;
          var ns = runs[r + 1][0], ne = runs[r + 1][1];
          // the plane of the slice: the axis along which the points of the next slice vary least; the grid is over the other two
          var lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
          for (var i = ns; i < ne; i++) for (var k = 0; k < 3; k++) { var v = pos[i * 3 + k]; if (v < lo[k]) lo[k] = v; if (v > hi[k]) hi[k] = v; }
          var nrm = 0; for (var k = 1; k < 3; k++) if (hi[k] - lo[k] < hi[nrm] - lo[nrm]) nrm = k;
          var u = (nrm + 1) % 3, w = (nrm + 2) % 3, cell = T, grid = new Map();
          for (var i = ns; i < ne; i++) { var key = Math.floor(pos[i * 3 + u] / cell) * 65536 + Math.floor(pos[i * 3 + w] / cell); var l = grid.get(key); if (l) l.push(i); else grid.set(key, [i]); }
          var nn = new Int32Array(e - s).fill(-1);
          for (var i = s; i < e; i++) {
            var cu = Math.floor(pos[i * 3 + u] / cell), cw = Math.floor(pos[i * 3 + w] / cell), best = T * T, bj = -1;
            for (var du = -1; du <= 1; du++) for (var dw = -1; dw <= 1; dw++) { var l = grid.get((cu + du) * 65536 + cw + dw); if (!l) continue; for (var q = 0; q < l.length; q++) { var d = d2(i, l[q]); if (d < best) { best = d; bj = l[q]; } } }
            nn[i - s] = bj;
          }
          for (var i = s; i < e; i++) {
            var lk = link[i - s]; if (!lk) continue;
            var j = lk === 2 ? (function () { var x = i; while (x > s && link[x - 1 - s] && link[x - 1 - s] !== 2) x--; return x; })() : i + 1;
            var p = nn[i - s], q2 = nn[j - s];
            if (p >= 0 && q2 >= 0) { if (p === q2) add(i, j, p); else if (d2(p, q2) <= 4 * T * T) { add(i, j, q2); add(i, q2, p); } else add(i, j, p); }
            else if (p >= 0) add(i, j, p); else if (q2 >= 0) add(i, j, q2);
          }
        }
        ranges.push([n0, n - n0]);
      }
      var idx = out.slice(0, n); self.postMessage({ idx: idx, ranges: ranges }, [idx.buffer]);
    };
  }.toString() + ')()';

  function mesh() {
    if (!data || data.meshState) return;
    data.meshState = 1;
    var w = new Worker(URL.createObjectURL(new Blob([WORKER], { type: 'text/javascript' })));
    w.onmessage = function (m) { data.idx = m.data.idx; data.ranges = m.data.ranges; data.meshState = 2; w.terminate(); upload(); if (look === 2) { say(); frame(); } };
    w.postMessage({ pos: data.pos, slice: data.slice, groups: data.groups.map(function (g) { return { start: g.start, n: g.n, pixel: g.pixel, spacing: g.spacing }; }) });
  }

  /* ---------- drawing ---------- */
  var VS = '#version 300 es\nin vec3 p;uniform mat4 vp,vw;uniform float sz;out vec3 vv;void main(){vv=(vw*vec4(p,1.)).xyz;gl_Position=vp*vec4(p,1.);gl_PointSize=sz;}';
  var FSP = '#version 300 es\nprecision highp float;uniform vec3 col;uniform vec2 dep;in vec3 vv;out vec4 o;void main(){float t=clamp(.5-(-vv.z-dep.x)/dep.y,0.,1.);o=vec4(col*(.3+.75*t),1.);}';
  var FSM = '#version 300 es\nprecision highp float;uniform vec3 col;in vec3 vv;out vec4 o;void main(){vec3 n=normalize(cross(dFdx(vv),dFdy(vv)));float l=abs(n.z);o=vec4(col*(.4+.6*l),1.);}';
  var P = null, VBO = null, IBO = null, VAO = null, colors = {};

  function sh(t, s) { var x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; }
  function prog(fs) { var p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.bindAttribLocation(p, 0, 'p'); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return { p: p, vp: gl.getUniformLocation(p, 'vp'), vw: gl.getUniformLocation(p, 'vw'), col: gl.getUniformLocation(p, 'col'), sz: gl.getUniformLocation(p, 'sz'), dep: gl.getUniformLocation(p, 'dep') }; }

  function ensureWord() {
    if (word) return;
    var st = D.createElement('style'); st.textContent = STYLE; D.head.appendChild(st);
    word = D.createElement('div'); word.id = 'lookword'; __ace.renderer.domElement.parentNode.appendChild(word);
  }
  function canvas() {
    if (cv) return;
    ensureWord();
    cv = D.createElement('canvas'); cv.id = 'ringsgl'; var g3 = __ace.renderer.domElement; g3.parentNode.insertBefore(cv, g3.nextSibling);
    gl = cv.getContext('webgl2', { alpha: true, depth: true, antialias: false, premultipliedAlpha: true });
    P = { pts: prog(FSP), msh: prog(FSM) };
    VAO = gl.createVertexArray(); gl.bindVertexArray(VAO); VBO = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, VBO);
    gl.bufferData(gl.ARRAY_BUFFER, data.pos, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    IBO = gl.createBuffer();
    var r = __ace.renderer, orig = r.render;
    /* while the points or the mesh show, the 3D body under them is hidden, so it is not drawn at all: only the camera moves on (Jamie, Dec 31 2026: "it stalls") */
    r.render = function (s, c) { if (look === 0 || !data || (look === 2 && data.meshState < 2 && !drawn)) return orig.apply(this, arguments); if (c === __ace.camera) { c.updateMatrixWorld(); moved = performance.now(); ask(); } };
  }
  function upload() { if (!gl || !data.idx) return; gl.bindVertexArray(VAO); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, IBO); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, data.idx, gl.STATIC_DRAW); }

  function hex(s) { var c = colors[s]; if (c) return c; var m = /^#?([0-9a-f]{6})/i.exec(String(s)) || [0, 'c8b8a0']; var v = parseInt(m[1], 16); return (colors[s] = [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255]); }
  function colorOf(p) {
    var L = __ace.body.parts, i, c = p.colorStr;
    if (p.pp === undefined) { p.pp = null; if (p.pid != null) for (i = 0; i < L.length; i++) if (L[i].row && String(L[i].row.id) === String(p.pid)) { p.pp = L[i]; break; } }
    if (p.pp && p.pp.color) return hex(p.pp.color);
    if (!layerColor[p.layer]) { for (i = 0; i < L.length; i++) if (L[i].layer === p.layer && L[i].color && L[i].tier > 0) { layerColor[p.layer] = L[i].color; break; } }
    return hex(layerColor[p.layer] || '#c8b8a0');
  }
  var layerColor = {};

  function mat() {
    var c = __ace.camera, P_ = c.projectionMatrix.elements, V = c.matrixWorldInverse.elements, o = new Float32Array(16);
    for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) { var s = 0; for (var k = 0; k < 4; k++) s += P_[k * 4 + j] * V[i * 4 + k]; o[i * 4 + j] = s; }
    return { vp: o, vw: new Float32Array(V) };
  }
  var sel = -1;
  function draw() {
    if (!data || !cv) return;
    var g3 = __ace.renderer.domElement, W = g3.width, H = g3.height;
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
    var m = mat(), pr = look === 2 ? P.msh : P.pts, dpr = W / (g3.clientWidth || W);
    gl.useProgram(pr.p); gl.uniformMatrix4fv(pr.vp, false, m.vp); gl.uniformMatrix4fv(pr.vw, false, m.vw); gl.bindVertexArray(VAO);
    var gs = data.groups, gi, g, c;
    if (look === 1) {
      gl.uniform1f(pr.sz, (dpr >= 2 ? 2 : 1) + (thin > 2 ? 1 : 0)); gl.bindBuffer(gl.ARRAY_BUFFER, VBO);
      var tg = __ace.controls.target, cp = __ace.camera.position; gl.uniform2f(pr.dep, Math.hypot(cp.x - tg.x, cp.y - tg.y, cp.z - tg.z), 450);
      for (gi = 0; gi < gs.length; gi++) { g = gs[gi]; c = colorOf(g.part); if (g.part.aim === sel) c = [Math.min(1, c[0] * 1.3 + .25), Math.min(1, c[1] * 1.3 + .25), Math.min(1, c[2] * 1.3 + .25)]; gl.uniform3f(pr.col, c[0], c[1], c[2]); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12 * thin, g.start * 12); gl.drawArrays(gl.POINTS, 0, Math.floor((g.n - 1) / thin) + 1); }
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    } else if (data.idx) {
      gl.disable(gl.CULL_FACE); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, IBO);
      for (gi = 0; gi < gs.length; gi++) { g = gs[gi]; var r = data.ranges[gi]; if (!r[1]) continue; c = colorOf(g.part); if (g.part.aim === sel) c = [Math.min(1, c[0] * 1.3 + .25), Math.min(1, c[1] * 1.3 + .25), Math.min(1, c[2] * 1.3 + .25)]; gl.uniform3f(pr.col, c[0], c[1], c[2]); gl.drawElements(gl.TRIANGLES, r[1], gl.UNSIGNED_INT, r[0] * 4); }
    }
  }
  /* one drawing a screen frame, never more; a share of the points while it moves, all that this screen can show once it rests */
  var asked = 0, moved = 0, rest = 0, thin = 1, SMALL = matchMedia('(pointer:coarse)').matches || Math.min(screen.width, screen.height) < 700;
  function ask() { if (asked) return; asked = requestAnimationFrame(function () { asked = 0; if (look < 1 || !cv) return; thin = performance.now() - moved < 180 ? (SMALL ? 8 : 3) : (SMALL ? 2 : 1); try { draw(); drawn = true; } catch (e) { console.warn('rings: ' + e.message); } if (thin > (SMALL ? 2 : 1)) { clearTimeout(rest); rest = setTimeout(ask, 200); } }); }
  function frame() { if (look > 0 && cv) { __ace.camera.updateMatrixWorld(); ask(); } }

  /* ---------- the looks ---------- */
  function say(txt) {
    if (word) word.textContent = txt || NAMES[look];
    if (btn) btn.setAttribute('aria-label', look === 0 ? 'only scanned parts: merged (tap again: the data points)' : look === 1 ? 'only scanned parts: the data points (tap again: the rough mesh)' : 'only scanned parts: the rough mesh (tap again: whole body)');
  }
  function apply() {
    var g3 = __ace.renderer.domElement;
    if (look === 0) { if (cv) cv.style.display = 'none'; g3.style.opacity = ''; say(); drawn = false; window.dispatchEvent(new Event('resize')); return; }
    if (!data) { say('Loading'); load().then(function () { if (look > 0) apply(); }).catch(function () { if (look > 0) say('No data points'); }); return; }
    canvas(); cv.style.display = 'block'; g3.style.opacity = '0';
    if (look === 2) { if (data.meshState === 0) mesh(); if (data.meshState < 2) { say('Joining'); frame(); return; } upload(); }
    say(); frame();
  }
  function off() { if (look !== 0 || (cv && cv.style.display !== 'none')) { look = 0; apply(); } if (word) word.textContent = ''; }

  D.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('#views [data-view=scan]'); if (!b || !ready()) return;
    btn = b; ensureWord();
    if (__ace.state.mode !== 'scan') { look = 0; load().then(function () { }, function () { }); setTimeout(function () { if (__ace.state.mode === 'scan') { look = 0; say(); } }, 0); return; }
    if (look < 2) { e.stopImmediatePropagation(); e.preventDefault(); look++; apply(); return; }
    look = 0; apply(); if (word) word.textContent = '';
  }, true);

  /* another view chosen: the extra looks go away */
  function watch() {
    if (!ready()) return setTimeout(watch, 300);
    var last = __ace.state.mode; setInterval(function () { var m = __ace.state.mode; if (m !== last) { last = m; if (m !== 'scan') off(); } }, 250);
  }
  watch();
  window.__rings = { look: function () { return look; }, part: function (aim) { var r = null; data.parts.forEach(function (p) { if (p.aim === aim) { colorOf(p); r = p; } }); return r && { pid: r.pid, pp: r.pp, label: r.label }; }, pts: function (aim) { var o = []; data.groups.forEach(function (g) { if (g.part.aim === aim) for (var i = g.start; i < g.start + g.n; i += 7) o.push(data.pos[i * 3], data.pos[i * 3 + 1], data.pos[i * 3 + 2]); }); return o; }, px: function () { draw(); var W = cv.width, H = cv.height, b = new Uint8Array(W * H * 4); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, b); var n = 0; for (var i = 3; i < b.length; i += 4) if (b[i]) n++; return [W, H, n, gl.getError()]; }, err: function () { return gl && gl.getError(); }, info: function () { return data && { points: data.total, groups: data.groups.length, tris: data.idx ? data.idx.length / 3 : 0, mesh: data.meshState }; } };

  /* ---------- a tap on a data point names its part like the merged part ---------- */
  var down = null;
  D.addEventListener('pointerdown', function (e) { down = { x: e.clientX, y: e.clientY, t: Date.now() }; }, true);
  D.addEventListener('pointerup', function (e) {
    if (!down || look === 0 || !data || !cv || e.target !== __ace.renderer.domElement) return;
    var d = down; down = null; if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 8 || Date.now() - d.t > 600) return;
    var g3 = __ace.renderer.domElement, rc = g3.getBoundingClientRect(), mm = mat(), vp = mm.vp, pos = data.pos, best = null, bw = 1e9, R = 16;
    var cx = (e.clientX - rc.left) / rc.width * 2 - 1, cy = 1 - (e.clientY - rc.top) / rc.height * 2, rx = R / rc.width * 2, ry = R / rc.height * 2;
    data.groups.forEach(function (g) {
      for (var i = g.start, E = g.start + g.n; i < E; i++) {
        var x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2], w = vp[3] * x + vp[7] * y + vp[11] * z + vp[15]; if (w <= 0 || w >= bw) continue;
        var sx = (vp[0] * x + vp[4] * y + vp[8] * z + vp[12]) / w - cx; if (sx > rx || sx < -rx) continue;
        var sy = (vp[1] * x + vp[5] * y + vp[9] * z + vp[13]) / w - cy; if (sy > ry || sy < -ry) continue;
        bw = w; best = g.part;
      }
    });
    if (!best) return;
    sel = best.aim; frame(); colorOf(best);
    if (best.pp) { var i = __ace.body.parts.indexOf(best.pp); if (i >= 0 && __ace.state.sel !== i) try { __ace.select(i); } catch (_) { } return; }
    var info = D.getElementById('info'), t = D.getElementById('it'), s = D.getElementById('is');
    if (info && t) { t.textContent = best.label; if (s) s.textContent = 'Data points of this scan. The body on the page has no part of this name, so there is nothing to compare.'; info.hidden = false; }
  }, true);
})();
