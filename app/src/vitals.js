// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. EB Garamond: SIL OFL, Google Fonts.
// vitals.js: the pop-up for a person whose scans are missing or lack date of birth, sex, height or weight.
//   ACEVitals.missing(have)  -> ['age','sex','height_mm','weight_g'] not known yet
//   ACEVitals.open(opts)     -> Promise of {age, sex, height_mm, weight_g, estimated, skipped, note, pictures}
//   opts: have {age,sex,height_mm,weight_g}, pictures true (no DICOM: also take screenshots), force true,
//         on 'YYYY-MM-DD' (date age is counted at), key (storage name), font (address of EB Garamond woff2)
// Everything stays on this device: values in localStorage, pictures handed back to the caller. Nothing is sent.
(function (g) {
  'use strict';
  const FIELDS = ['age', 'sex', 'height_mm', 'weight_g'];
  // ICRP Publication 89 (2002) reference adults: male 176 cm 73 kg, female 163 cm 60 kg.
  const AVG = { male: [1760, 73000], female: [1630, 60000], none: [1695, 66500] }, AVG_AGE = 35;
  const known = (v) => v !== null && v !== undefined && v !== '';
  const missing = (have) => FIELDS.filter((f) => !known((have || {})[f]));

  function ageOn(dob, on) {
    const b = new Date(dob + 'T00:00:00'), t = on ? new Date(on + 'T00:00:00') : new Date();
    let a = t.getFullYear() - b.getFullYear();
    if (t.getMonth() < b.getMonth() || (t.getMonth() === b.getMonth() && t.getDate() < b.getDate())) a--;
    return a;
  }

  // plain checks; empty fields are allowed here and listed by the caller
  function check(v, on) {
    const bad = [], out = {};
    if (v.dob) {
      const a = ageOn(v.dob, on);
      if (!(a >= 0 && a <= 120)) bad.push('Check the date of birth.'); else out.age = a;
    }
    if (v.weight !== '' && v.weight != null) {
      const kg = Number(v.weight) * (v.wu === 'lb' ? 0.45359237 : 1);
      if (!(kg >= 1 && kg <= 400)) bad.push('Check the weight.'); else out.weight_g = Math.round(kg * 1000);
    }
    const cm = v.hu === 'cm' ? Number(v.cm || 0) : Number(v.ft || 0) * 30.48 + Number(v.in || 0) * 2.54;
    if (v.hu === 'cm' ? v.cm : (v.ft || v.in)) {
      if (!(cm >= 30 && cm <= 250)) bad.push('Check the height.'); else out.height_mm = Math.round(cm * 10);
    }
    return { bad, out };
  }

  // fill what is still unknown with an adult average and say which
  function finish(have, got, skipped, pictures) {
    const r = {}, estimated = [];
    for (const f of FIELDS) r[f] = known(got[f]) ? got[f] : (known((have || {})[f]) ? have[f] : null);
    const avg = AVG[r.sex] || AVG.none;
    if (r.age === null) { r.age = AVG_AGE; estimated.push('age'); }
    if (r.height_mm === null) { r.height_mm = avg[0]; estimated.push('height_mm'); }
    if (r.weight_g === null) { r.weight_g = avg[1]; estimated.push('weight_g'); }
    const words = { age: 'age', height_mm: 'height', weight_g: 'weight' };
    let note = estimated.length ? 'An adult average is used for ' + estimated.map((f) => words[f]).join(', ') + '.' : '';
    if (r.sex === null) note += (note ? ' ' : '') + 'No standard body chosen: pick female or male to compare.';
    return Object.assign(r, { estimated, skipped, note, pictures: pictures || [] });
  }

  const CSS = (font) => `
@font-face{font-family:"ACE Garamond";src:url(${font}) format("woff2");font-weight:400 800;font-display:swap}
.acv-back{position:fixed;inset:0;z-index:2147483000;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;padding:8px;touch-action:manipulation}
.acv{box-sizing:border-box;width:min(380px,100%);max-height:100%;overflow:auto;background:#c0c0c0;color:#000;border:2px solid;border-color:#fff #000 #000 #fff;box-shadow:inset -1px -1px #808080,inset 1px 1px #dfdfdf;padding:3px;font:17px/1.25 "ACE Garamond","EB Garamond",Garamond,serif}
.acv *{box-sizing:border-box;font:inherit}
.acv-bar{display:flex;justify-content:space-between;align-items:center;background:linear-gradient(90deg,#000080,#1084d0);color:#fff;font-weight:700;padding:2px 2px 2px 6px}
.acv button,.acv .acv-btn{display:inline-block;width:auto;margin:0;text-align:center;min-width:44px;background:#c0c0c0;color:#000;border:2px solid;border-color:#fff #000 #000 #fff;box-shadow:inset -1px -1px #808080;min-height:44px;padding:4px 12px;cursor:pointer}
.acv button:active{border-color:#000 #fff #fff #000}
.acv button.on{background:#000080;color:#fff;border-color:#000 #fff #fff #000}
.acv-x{min-width:44px;font-weight:700}
.acv-body{padding:8px 8px 4px}
.acv fieldset{border:0;margin:0 0 6px;padding:0;min-width:0}
.acv legend{padding:0 0 2px;font-weight:600}
.acv-row{display:flex;gap:4px;align-items:center;flex-wrap:wrap}
.acv input[type=date],.acv input[type=number]{background:#fff;color:#000;border:2px solid;border-color:#808080 #fff #fff #808080;min-height:44px;padding:4px 6px;width:100%}
.acv input.acv-n{width:60px;flex:1 1 50px;min-width:0}
.acv [hidden]{display:none!important}
.acv-drop{border:2px dashed #404040;padding:8px;background:#fff;text-align:center}
.acv-err{color:#800000;font-weight:700;min-height:1.2em}
.acv-fine{font-size:14px;margin:6px 0 0}`;

  function open(opts) {
    const o = Object.assign({ have: {}, pictures: false, force: false, key: 'ace.vitals', font: '' }, opts || {});
    const need = missing(o.have);
    if (!need.length && !o.pictures && !o.force) return Promise.resolve(finish(o.have, {}, false, []));
    const want = o.force ? FIELDS : need;
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(o.key) || '{}'); } catch (e) { saved = {}; }
    const v = Object.assign({ dob: '', weight: '', wu: 'lb', hu: 'ft', ft: '', in: '', cm: '', gender: '', body: '' }, saved);
    const pics = [];
    const doc = document, style = doc.createElement('style');
    style.textContent = CSS(o.font);
    const back = doc.createElement('div');
    back.className = 'acv-back';
    const has = (f) => want.includes(f);
    back.innerHTML = `<div class="acv" role="dialog" aria-modal="true" aria-labelledby="acv-t">
<div class="acv-bar"><span id="acv-t">About this person</span><button type="button" class="acv-x" aria-label="Close">X</button></div>
<form class="acv-body" novalidate>
${o.pictures ? `<fieldset><legend>Screenshots of the scans (one or many)</legend><div class="acv-drop"><label class="acv-btn" style="display:inline-block;padding:10px 14px">Choose pictures<input type="file" accept="image/*" multiple hidden data-pick></label> <label class="acv-btn" style="display:inline-block;padding:10px 14px">Camera<input type="file" accept="image/*" capture="environment" hidden data-pick></label><div data-count>or drop or paste them here</div></div></fieldset>` : ''}
${has('age') ? '<fieldset><legend>Date of birth</legend><input type="date" name="dob" min="1900-01-01"></fieldset>' : ''}
${has('weight_g') ? '<fieldset><legend>Weight</legend><div class="acv-row"><input class="acv-n" type="number" inputmode="decimal" name="weight" min="0" step="any" aria-label="Weight"><button type="button" data-set="wu=lb">lb</button><button type="button" data-set="wu=kg">kg</button></div></fieldset>' : ''}
${has('height_mm') ? '<fieldset><legend>Height</legend><div class="acv-row"><input class="acv-n" type="number" inputmode="numeric" name="ft" min="0" aria-label="Feet" placeholder="ft" data-u="ft"><input class="acv-n" type="number" inputmode="decimal" name="in" min="0" step="any" aria-label="Inches" placeholder="in" data-u="ft"><input class="acv-n" type="number" inputmode="decimal" name="cm" min="0" step="any" aria-label="Centimeters" placeholder="cm" data-u="cm"><button type="button" data-set="hu=ft">ft/in</button><button type="button" data-set="hu=cm">cm</button></div></fieldset>' : ''}
${has('sex') ? '<fieldset><legend>Gender</legend><div class="acv-row"><button type="button" data-set="gender=female">Female</button><button type="button" data-set="gender=male">Male</button><button type="button" data-set="gender=other">Other / rather not say</button></div></fieldset><fieldset data-body hidden><legend>Anatomy differs by sex. Which standard body to compare with?</legend><div class="acv-row"><button type="button" data-set="body=female">Female body</button><button type="button" data-set="body=male">Male body</button></div></fieldset>' : ''}
<div class="acv-err" role="alert"></div>
<div class="acv-row"><button type="submit">Save</button><button type="button" data-skip>Skip</button></div>
<p class="acv-fine">Saved on this device only, never sent. Skip and an adult average is used. For education only. Not medical advice.</p>
</form></div>`;
    doc.head.appendChild(style);
    doc.body.appendChild(back);
    const form = back.querySelector('form');
    const paint = () => {
      for (const b of back.querySelectorAll('[data-set]')) {
        const [k, val] = b.dataset.set.split('=');
        b.classList.toggle('on', v[k] === val); b.setAttribute('aria-pressed', v[k] === val);
      }
      for (const i of back.querySelectorAll('[data-u]')) i.hidden = i.dataset.u !== v.hu;
      const bf = back.querySelector('[data-body]');
      if (bf) bf.hidden = v.gender !== 'other';
    };
    for (const i of form.querySelectorAll('input[name]')) { i.value = v[i.name] || ''; i.addEventListener('input', () => { v[i.name] = i.value; }); }
    paint();
    const add = (list) => {
      for (const f of list || []) if (/^image\//.test(f.type) || /\.(png|jpe?g|heic|webp|gif|bmp|tiff?)$/i.test(f.name || '')) pics.push(f);
      const c = back.querySelector('[data-count]');
      if (c) c.textContent = pics.length ? pics.length + (pics.length === 1 ? ' picture added' : ' pictures added') : 'or drop or paste them here';
    };
    return new Promise((resolve) => {
      const onPaste = (e) => { if (o.pictures && e.clipboardData) add(e.clipboardData.files); };
      const onKey = (e) => { if (e.key === 'Escape') done(true); };
      const done = (skipped) => {
        const c = check(skipped ? { wu: v.wu, hu: v.hu, weight: '' } : v, o.on);
        if (c.bad.length) { back.querySelector('.acv-err').textContent = c.bad.join(' '); return; }
        const got = c.out;
        const sex = v.gender === 'other' ? v.body : v.gender;
        if (!skipped && sex) got.sex = sex;
        if (!skipped && v.gender === 'other' && !v.body) { back.querySelector('.acv-err').textContent = 'Pick which standard body to compare with.'; return; }
        if (!skipped) { try { localStorage.setItem(o.key, JSON.stringify(v)); } catch (e) { /* private window: not kept */ } }
        doc.removeEventListener('paste', onPaste); doc.removeEventListener('keydown', onKey);
        back.remove(); style.remove();
        resolve(finish(o.have, got, skipped, pics));
      };
      doc.addEventListener('paste', onPaste); doc.addEventListener('keydown', onKey);
      back.addEventListener('click', (e) => {
        const t = e.target.closest('button');
        if (e.target === back) return done(true);
        if (!t) return;
        if (t.classList.contains('acv-x') || t.hasAttribute('data-skip')) return done(true);
        if (t.dataset.set) { const [k, val] = t.dataset.set.split('='); v[k] = val; paint(); }
      });
      back.addEventListener('dragover', (e) => e.preventDefault());
      back.addEventListener('drop', (e) => { e.preventDefault(); if (o.pictures) add(e.dataTransfer.files); });
      for (const i of back.querySelectorAll('[data-pick]')) i.addEventListener('change', () => { add(i.files); i.value = ''; });
      form.addEventListener('submit', (e) => { e.preventDefault(); done(false); });
    });
  }

  g.ACEVitals = { open, missing, check, finish, ageOn };
})(typeof window !== 'undefined' ? window : globalThis);
