// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
/* Report a bug button. Use: <script src="report-bug.js" data-version="1.0" defer></script>
   Nothing leaves the page until the person presses Send. The report goes privately to Studio 3 with only what they typed,
   the project, the version, the browser and the screen size. To use your own button, give any element data-report-bug.
   The project name must be on the receiver's list (PROJECTS in its wrangler.jsonc). */
(function () {
  var me = document.currentScript, version = (me && me.getAttribute("data-version")) || "";
  var project = (me && me.getAttribute("data-project")) || "ACE";
  var endpoint = (me && me.getAttribute("data-endpoint")) || "https://studio3-bug-reports.studio3ari.workers.dev/report";
  var size = screen.width + " x " + screen.height, device = navigator.userAgent + ", screen " + size, box;
  function el(tag, css, props) {
    var e = document.createElement(tag); e.style.cssText = css || "";
    for (var k in props || {}) e[k] = props[k];
    return e;
  }
  function build() {
    var field = "display:block;box-sizing:border-box;width:100%;margin:6px 0 14px;padding:10px;font:inherit;font-size:16px;color:inherit;background:transparent;border:1px solid currentColor";
    var press = "min-height:44px;padding:0 16px;font:inherit;font-size:16px;color:inherit;background:transparent;border:1px solid currentColor;touch-action:manipulation;cursor:pointer";
    box = el("dialog", "box-sizing:border-box;width:min(440px,calc(100vw - 24px));max-height:85vh;overflow:auto;padding:20px;border:1px solid currentColor;color:CanvasText;background:Canvas");
    var f = el("form", "margin:0");
    var fields = el("div");
    var what = el("label", "display:block", { textContent: "What went wrong?" });
    var text = el("textarea", field + ";resize:vertical", { name: "message", rows: 5, required: true });
    what.appendChild(text);
    var mail = el("label", "display:block", { textContent: "Your email, if you want an answer" });
    var input = el("input", field, { type: "email", name: "email", autocomplete: "email" });
    mail.appendChild(input);
    var trap = el("input", "display:none", { type: "text", name: "x_trap", tabIndex: -1, autocomplete: "off" });
    trap.setAttribute("aria-hidden", "true");
    fields.append(what, mail, trap, el("p", "margin:0 0 14px", { textContent: "This goes privately to Studio 3. Please leave out names, health details and scans." }));
    var status = el("p", "margin:0 0 14px;overflow-wrap:anywhere");
    status.setAttribute("role", "status");
    var row = el("div", "display:flex;gap:10px"), no = el("button", press, { type: "button", textContent: "Cancel" });
    var send = el("button", press, { type: "submit", textContent: "Send" }), sent = false, busy = false;
    no.addEventListener("click", function () { box.close(); });
    row.append(send, no);
    var q = new URLSearchParams({ template: "bug.yml", version: version, device: device });
    var hub = el("a", "display:inline-block;margin-top:14px;color:inherit", { textContent: "Or report it publicly on GitHub", target: "_blank", rel: "noopener",
      href: "https://github.com/STUDIO3space/" + encodeURIComponent(project) + "/issues/new?" + q.toString() });
    f.append(fields, status, row, hub);
    function fail(why) {
      status.textContent = why + " Your text is still here. You can try again, or report it publicly on GitHub with the link below.";
      hub.scrollIntoView({ block: "nearest" });
    }
    f.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (busy || sent) return;
      if (text.value.length > 4000) return fail("Not sent: 4000 characters at most, this has " + text.value.length + ".");
      if (!text.value.trim()) return fail("Not sent: the box is empty.");
      busy = true; send.disabled = true; status.textContent = "Sending...";
      var stop = new AbortController(), timer = setTimeout(function () { stop.abort(); }, 15000);
      // text/plain keeps this a "simple" request: no preflight, also from file:// pages
      fetch(endpoint, { method: "POST", signal: stop.signal, headers: { "content-type": "text/plain;charset=UTF-8" },
        body: JSON.stringify({ message: text.value, email: input.value.trim(), project: project, version: version,
          browser: navigator.userAgent, screen: size, x_trap: trap.value }) })
        .then(function (r) { return r.json().then(function (j) { if (!r.ok || !j.ok) throw j; }); })
        .then(function () {
          sent = true; f.reset(); fields.hidden = true; hub.hidden = true; send.hidden = true;
          status.textContent = "Sent. Thank you."; no.textContent = "Close"; no.focus();
        })
        .catch(function (e) {
          var code = e && e.error;
          fail(code === "too_many" ? "Not sent: too many reports for today." : code === "email" ? "Not sent: check the email address." :
            code === "too_long" ? "Not sent: the text is too long." : "Not sent.");
        })
        .finally(function () { clearTimeout(timer); busy = false; send.disabled = false; });
    });
    box.addEventListener("close", function () {
      if (!sent) return;
      sent = false; fields.hidden = false; hub.hidden = false; send.hidden = false; status.textContent = ""; no.textContent = "Cancel";
    });
    box.appendChild(f); document.body.appendChild(box);
  }
  function show() { if (!box) build(); box.showModal(); }
  function start() {
    var own = document.querySelectorAll("[data-report-bug]");
    if (!own.length) {
      own = [el("button", "position:fixed;right:calc(12px + env(safe-area-inset-right));bottom:calc(12px + env(safe-area-inset-bottom));z-index:9999;" +
        "min-height:44px;padding:0 14px;font:inherit;font-size:16px;color:CanvasText;background:Canvas;border:1px solid currentColor;touch-action:manipulation;cursor:pointer",
        { type: "button", textContent: "Report a bug" })];
      document.body.appendChild(own[0]);
    }
    own.forEach(function (e) { e.addEventListener("click", show); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
