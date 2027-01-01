// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
/* The app updates itself: nobody deletes it from the Home Screen and adds it again.
   Any Studio 3 web app: <script src="/selfupdate.js" data-version="/api/version"></script>, where that address answers a short text that changes
   whenever a page file changes. It asks on coming back to the app and once a minute while it is open, then reloads by itself, on the same tab, once nobody has touched it for 3 minutes.
   It waits while he types, or while window.S3_HOLD() is true (recording, sending, editing). */
(function () {
  'use strict';
  var url = document.currentScript.getAttribute('data-version') || '/api/version', mine = null, touched = 0, due = false, KEEP = 's3-tab';
  function hold() {
    var a = document.activeElement;
    try { if (window.S3_HOLD && window.S3_HOLD()) return true; } catch (e) {}
    return !!a && (/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName) || a.isContentEditable);
  }
  function turn(now) {
    if (!due || document.hidden || hold() || !now && Date.now() - touched < 180000) return;
    var on = document.querySelector('.tab.on'); try { if (on && on.dataset.v) sessionStorage.setItem(KEEP, on.dataset.v); } catch (e) {}
    location.reload();
  }
  function ask(now) {
    if (document.hidden) return;
    fetch(url, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw 0; return r.text(); }).then(function (v) {
      if (mine === null) mine = v; else if (v !== mine) { due = true; turn(now); }
    }).catch(function () {});
  }
  ['pointerdown', 'keydown', 'scroll'].forEach(function (n) { document.addEventListener(n, function () { touched = Date.now(); }, { capture: true, passive: true }); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) ask(true); });
  window.addEventListener('pageshow', function (e) { if (e.persisted) ask(true); });
  setInterval(function () { ask(false); }, 60000); setInterval(function () { turn(false); }, 5000);
  window.addEventListener('load', function () {
    ask(false);
    try { var t = sessionStorage.getItem(KEEP); sessionStorage.removeItem(KEEP); var b = t && document.querySelector('.tab[data-v="' + t + '"]'); if (b && !b.classList.contains('on')) b.click(); } catch (e) {}
  });
})();
