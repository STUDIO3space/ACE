// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// "Get the materials": the standard body and the public sets are not inside this program. This panel shows each one's name, size and license FIRST,
// then asks look.py (this computer only) to download from the official place. Where a source needs an account or an agreement it shows only the link.
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const mb = (n) => (n == null ? 'size not stated' : n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB');

export async function open() {
  const host = document.createElement('div');
  host.id = 'materials';
  host.style.cssText = 'position:fixed;inset:0;z-index:50;overflow:auto;background:var(--desk);color:var(--txt);padding:calc(var(--sat) + 12px) 12px calc(var(--sab) + 12px);touch-action:pan-y;user-select:text;-webkit-user-select:text';
  document.body.appendChild(host);
  // the body page listens for touches on the whole document and captures the pointer: keep this panel's taps to itself
  for (const ev of ['pointerdown', 'pointerup', 'pointermove', 'touchstart', 'touchend', 'touchmove', 'wheel']) host.addEventListener(ev, (e) => e.stopPropagation());
  let data;
  try { data = await fetch('api/materials').then((r) => { if (!r.ok) throw 0; return r.json(); }); }
  catch (e) { host.innerHTML = '<div class="bevel" style="padding:14px;max-width:640px;margin:auto"><b>The standard body is not on this computer yet.</b><p>Start the app with <code>python app/look.py</code> (or <code>ace materials get</code>). It shows what to get, then fetches it from the official places.</p></div>'; return; }
  const draw = () => {
    const todo = data.items.filter((i) => i.can_download && i.status !== 'here');
    const total = todo.filter((i) => i.default).reduce((a, i) => a + (i.size_bytes || 0), 0);
    host.innerHTML = '<div class="bevel" style="max-width:720px;margin:auto;padding:14px"><h2 style="margin:0 0 6px">Get the materials</h2>' +
      '<p style="margin:0 0 10px">No scan or body model is inside this program. Each item below comes from its official place to your own computer, only when you press the button. Nothing is sent anywhere.</p>' +
      data.items.map((i) => '<div class="sunk" style="padding:8px;margin:6px 0"><label style="display:flex;gap:8px;align-items:flex-start">' +
        (i.can_download ? '<input type="checkbox" data-id="' + esc(i.id) + '"' + (i.default ? ' checked' : '') + (i.status === 'here' ? ' disabled' : '') + '>' : '<span style="width:18px"></span>') +
        '<span><b>' + esc(i.name) + '</b> <small>(' + esc(i.status === 'here' ? 'here' : i.status) + ')</small><br>' + esc(i.used_for) + '<br>' +
        '<small>Size: <b>' + mb(i.size_bytes) + '</b> · License: <b>' + esc(i.license) + '</b><br>Credit: ' + esc(i.credit) + '<br>' +
        '<a href="' + esc(i.official_page) + '" target="_blank" rel="noopener">official page</a>' +
        (i.access && i.access.what_to_do ? '<br><b>By hand:</b> ' + esc(i.access.what_to_do) : '') + '</small></span></label></div>').join('') +
      '<div style="position:sticky;bottom:0;background:var(--face);padding:6px 0"><p id="mstate" style="min-height:1.4em;margin:0 0 4px"></p><button id="mget" class="bevel" style="padding:10px 16px;font-size:17px"' + (todo.length ? '' : ' disabled') + '>Get the materials (' + mb(total) + ')</button></div></div>';
    host.querySelectorAll('input[type=checkbox]').forEach((c) => c.addEventListener('change', () => {
      const t = [...host.querySelectorAll('input:checked')].reduce((a, e) => a + (data.items.find((i) => i.id === e.dataset.id).size_bytes || 0), 0);
      host.querySelector('#mget').textContent = 'Get the materials (' + mb(t) + ')';
    }));
    host.querySelector('#mget').onclick = async () => {
      const ids = [...host.querySelectorAll('input:checked')].map((e) => e.dataset.id);
      if (!ids.length) return;
      host.querySelector('#mget').disabled = true;
      await fetch('api/materials/get', { method: 'POST', body: JSON.stringify({ ids }) });
      poll();
    };
  };
  const poll = async () => {
    const s = await fetch('api/materials/progress').then((r) => r.json()).catch(() => null);
    const el = host.querySelector('#mstate');
    if (s && el) el.textContent = s.say || '';
    if (s && s.running) return setTimeout(poll, 700);
    if (s && s.finished) {
      if (s.built) return location.reload();
      data = await fetch('api/materials').then((r) => r.json()); draw();
      const e2 = host.querySelector('#mstate'); if (e2) e2.textContent = s.say || '';
    }
  };
  draw(); poll();
}
