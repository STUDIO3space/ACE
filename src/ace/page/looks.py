"""looks.py PORT OUTDIR GROUP : the page in Chrome at phone size. GROUP whole = front, side, back with every cut off; front|side|across = that one straight cut.
ready.py starts the 4 groups AT THE SAME TIME (4 browsers). Writes numbered PNGs."""
import sys, os
from playwright.sync_api import sync_playwright
port, out, group = sys.argv[1:4]
SET = """([az])=>{const A=window.__ace,B=A.body.box,c=A.camera,t=A.controls;t.autoRotate=false;t.enableDamping=false;const H=B.max.y-B.min.y,cx=(B.min.x+B.max.x)/2,cz=(B.min.z+B.max.z)/2;
const ty=B.min.y+H*.5,fov=c.fov*Math.PI/180,d=(H*1.15/2)/Math.tan(fov/2),a=az*Math.PI/180;t.target.set(cx,ty,cz);c.position.set(cx+Math.sin(a)*d,ty,cz+Math.cos(a)*d);c.up.set(0,1,0);c.lookAt(t.target);t.update()}"""
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1.5); pg.set_default_timeout(600000)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto("http://127.0.0.1:%s/index.html?nosw=1" % port, wait_until="commit"); pg.wait_for_function("window.__ace&&window.__ace.state.ready", timeout=900000); pg.wait_for_timeout(8000)
    for _ in range(10):
        if not pg.evaluate("window.__ace.opening()"): break
        pg.evaluate("(()=>{const v=document.getElementById('veil');if(v&&!v.hidden)v.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))})()"); pg.wait_for_timeout(3000)
    pg.wait_for_timeout(4000)
    if pg.evaluate("window.__ace.state.images"): pg.locator('button[aria-label="scan images on and off"]').first.click(); pg.wait_for_timeout(2500)
    # front, side and back start WHOLE: every cut off (the page may open with a cut on; a pressed cut button is pressed again to turn it off)
    for d in ('front', 'side', 'across'):
        b_ = pg.locator('[data-dir=%s]' % d).first
        if b_.count() and b_.get_attribute('aria-pressed') == 'true': b_.click(); pg.wait_for_timeout(1500)
    sec = pg.locator('button[aria-label="section on and off"]').first
    if sec.count() and sec.get_attribute('aria-pressed') == 'true': sec.click(); pg.wait_for_timeout(1500)
    print('cut on after switching off:', pg.evaluate("[...document.querySelectorAll('[data-dir]')].some(b=>b.getAttribute('aria-pressed')==='true')"), flush=True)
    for n, (name, az) in enumerate((('front', 0), ('side', 90), ('back', 180))):
        if group != 'whole': break
        pg.evaluate(SET, [az]); pg.wait_for_timeout(2500); pg.screenshot(path=os.path.join(out, '%d-%s.png' % (n + 1, name)))
    for n, d in enumerate(('front', 'side', 'across')):
        if d != group: continue
        try:
            pg.locator('[data-dir=%s]' % d).first.click(timeout=20000); pg.wait_for_timeout(2500)
            if pg.locator('#align').is_visible(): pg.locator('#align').click()
            pg.wait_for_timeout(4000)
        except Exception as e: errs.append('cut %s: %s' % (d, str(e)[:120]))
        pg.screenshot(path=os.path.join(out, '%d-cut-%s.png' % (n + 4, d)))
    print('errors', errs[:5]); b.close()
