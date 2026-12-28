"""ทดสอบ GPS Navigator โดยจำลองบริการแผนที่ ค้นหา และเส้นทาง
ใช้: pip install playwright && playwright install chromium && python tests/test_nav.py
"""
import base64, json, os, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
PAGE = Path(__file__).resolve().parent.parent / "index.html"
LIBS = os.environ.get("NAV_LIBS")            # โฟลเดอร์ node_modules ถ้าต้องการทดสอบแบบไม่ใช้เน็ต
CORS = {"access-control-allow-origin": "*"}
LAT, LNG = 13.7460, 100.5340
M_LAT, M_LNG = 1 / 111195, 1 / (111195 * 0.97136)
A, B = [LNG, LAT], [LNG + 1500 * M_LNG, LAT]                  # ไปทางตะวันออก 1500 ม.
C = [B[0], LAT + 400 * M_LAT]                                 # แล้วขึ้นเหนือ 400 ม.
DEST = [C[0] - 40 * M_LNG, C[1]]                              # หมุดอยู่ซ้ายมือ ห่างถนน 40 ม.
V = [LNG + 700 * M_LNG, LAT]


def step(coords, name, kind, mod, dur):
    return {"geometry": {"coordinates": coords}, "name": name, "duration": dur, "distance": 1,
            "maneuver": {"type": kind, "modifier": mod, "location": coords[0]}}


def route_json(url):
    tail = [step([B, C], "ถนนสอง", "turn", "left", 40), step([C, C], "", "arrive", "left", 0)]
    if url.split("/driving/")[1].count(";") == 2:
        legs = [{"steps": [step([A, V], "ถนนหนึ่ง", "depart", "right", 60), step([V, V], "", "arrive", "right", 0)]},
                {"steps": [step([V, B], "ถนนหนึ่ง", "depart", "right", 60)] + tail}]
    else:
        legs = [{"steps": [step([A, B], "ถนนหนึ่ง", "depart", "right", 120)] + tail}]
    return {"code": "Ok", "routes": [{"duration": 160, "distance": 1900, "legs": legs}]}


def handle(route):
    url = route.request.url
    if url.startswith("http://localhost/"):
        return route.fulfill(path=str(PAGE), content_type="text/html; charset=utf-8")
    lib = re.match(r"https://cdn\.jsdelivr\.net/npm/((?:@[^/]+/)?[^@/]+)@[^/]+/([^?]*)", url)
    if lib:
        return route.fulfill(path=str(Path(LIBS) / lib[1] / lib[2])) if LIBS else route.continue_()
    if "lyrs=" in url:                       # ภาพดาวเทียม Google ถ้าโหลดไม่ได้แอปจะสลับไปแผนที่สำรอง
        return route.fulfill(body=TILE, content_type="image/png", headers=CORS)
    if "valhalla" in url:
        return route.fulfill(status=500, body="{}", headers=CORS)
    if "/route/v1/driving/" in url:
        return route.fulfill(json=route_json(url), headers=CORS)
    if "/styles/" in url:
        return route.fulfill(json={"version": 8, "sources": {}, "layers": [
            {"id": "bg", "type": "background", "paint": {"background-color": "#e8e6df"}}]}, headers=CORS)
    if "reverseGeocode" in url:
        return route.fulfill(json={"address": {"ShortLabel": "ถนนหนึ่ง", "LongLabel": "ถนนหนึ่ง"}}, headers=CORS)
    if "findAddressCandidates" in url:
        def cand(name, x, y):
            return {"address": name, "location": {"x": x, "y": y}, "attributes": {"PlaceName": name, "LongLabel": name}}
        if "category=Hotel" in url:
            return route.fulfill(json={"candidates": [cand("บ้านพักตำรวจ", *DEST), cand("โรงแรมทดสอบ", *DEST)]}, headers=CORS)
        return route.fulfill(json={"candidates": [cand("ปั๊มทดสอบ", *DEST), cand("ปั๊มไกล", DEST[0] + .02, DEST[1])]}, headers=CORS)
    return route.abort()


MEASURE = """async sec => { const p = () => { const l = __me.getLngLat(); return [performance.now(), l.lng * %f, l.lat * 111195]; };
  let a = p(), first = a, sum = 0, jump = 0;
  while (a[0] - first[0] < sec * 1000) { await new Promise(r => requestAnimationFrame(r)); const b = p(), d = Math.hypot(b[1] - a[1], b[2] - a[2]); sum += d; jump = Math.max(jump, d); a = b; }
  return { kmh: sum / (a[0] - first[0]) * 3600, jump }; }""" % (111195 * 0.97136)
SPY = """let M; Object.defineProperty(window, 'maplibregl', { get: () => M, set(v) { const K = v.Marker;
  v.Marker = class extends K { setRotation(a) { window.__me = this; return super.setRotation(a); } }; M = v; } });"""
ANDROID = "Mozilla/5.0 (Linux; Android 15; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"
TILE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
CLEAR = """() => { const r = document.querySelector('.me-icon').getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
  return [[x, y], [x - 20, y], [x + 20, y], [x, y - 20], [x, y + 20]].every(p => document.elementFromPoint(...p)?.closest('#map')); }"""
TOAST = """async () => { $('#toastText').text('ค้นหาไม่สำเร็จ ตรวจสอบอินเทอร์เน็ตแล้วลองใหม่'); bootstrap.Toast.getOrCreateInstance('#toast').show();
  await new Promise(r => setTimeout(r, 400)); const b = q => document.querySelector(q).getBoundingClientRect(), t = b('#toast');
  const hit = ['.me-icon', '#speedBtn', '.fabs', '#sheet', '.banner'].filter(q => { const o = b(q); return t.left < o.right && o.left < t.right && t.top < o.bottom && o.top < t.bottom; });
  const app = document.querySelector('#app'); app.classList.add('is-pick'); if (b('#toast').height > 90) hit.push('ยืดตอนเลือกจุดแวะ'); app.classList.remove('is-pick');
  const color = q => getComputedStyle(document.querySelector(q)).backgroundColor;
  const day = color('#toast') === color('#sheet'); document.documentElement.dataset.bsTheme = 'dark'; await new Promise(r => setTimeout(r, 400));
  const night = color('#toast') === color('#sheet'); document.documentElement.dataset.bsTheme = 'light'; return { hit, theme: day && night, shown: t.width > 0 }; }"""
FEED = "() => { window.__t = setInterval(() => dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute', { ...__o, absolute: true })), 60); }"
failed = []


def check(name, ok, detail=""):
    print("ผ่าน " if ok else "ไม่ผ่าน", name, detail)
    if not ok:
        failed.append(name)


def open_route(ctx, errors, cfg):
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(SPY + "localStorage.setItem('nav-cfg', %s);" % json.dumps(json.dumps(cfg)))
    page.goto("http://localhost/?at=%f,%f" % (LAT, LNG))
    page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งจำลอง'")
    page.click(".chip >> nth=0")
    page.click("#results .row-btn >> text=ปั๊มทดสอบ")
    page.wait_for_selector(".route-card", state="visible")
    return page


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    errors = []
    for label, w, h in (("มือถือ", 390, 844), ("แนวนอน", 740, 360), ("คอม", 1280, 800)):
        ctx = browser.new_context(viewport={"width": w, "height": h}); ctx.route("**/*", handle)
        page = open_route(ctx, errors, {"simKmh": 80, "simX": 1})
        check(label + ": ไม่ล้นจอด้านข้าง", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        check(label + ": ไม่มีแถบเครดิตบังแผนที่", page.locator(".maplibregl-ctrl-attrib").count() == 0)
        check(label + ": เปิดครั้งแรกเป็นดาวเทียม Google สีกลางวัน", page.evaluate("$('.layer-card.on').data('layer') + $('[data-theme-pick].on').data('themePick')") == "googlelight")
        size = "(() => { const c = document.querySelector('#map canvas'); return c.clientWidth + 'x' + c.clientHeight; })()"
        full = page.evaluate(size); page.click(".js-fold:visible"); page.wait_for_timeout(700)
        check(label + ": ย่อแผงแล้วแผนที่ไม่ถูกดัน", full == page.evaluate(size) == "%dx%d" % (w, h), full)
        page.click(".js-fold:visible"); page.wait_for_timeout(700)
        b = page.locator("#startBtn").bounding_box()
        check(label + ": ปุ่มเริ่มนำทางอยู่ในจอ", b["y"] + b["height"] <= h, str(b))
        page.click("#simBtn"); page.wait_for_selector("#view-nav", state="visible")
        if label == "มือถือ":
            page.wait_for_timeout(16000)
            m = page.evaluate(MEASURE, 3)
            check("ความเร็วจำลองตรงกับที่ตั้ง 80", abs(m["kmh"] - 80) < 3, "วัดได้ %.1f" % m["kmh"])
            check("รถวิ่งต่อเนื่อง", m["jump"] < 5, "ก้าวใหญ่สุด %.1f ม." % m["jump"])
        page.evaluate("$('#app').hasClass('folded') && $('.js-fold:visible').first().click()")
        page.wait_for_timeout(1500)                     # รอกล้องหยุดเลื่อน
        check(label + ": เปิดเมนูแล้วไม่บังรถ", page.evaluate(CLEAR))
        cut = page.evaluate("$('#view-nav .act:visible').get().filter(e => e.scrollWidth > e.clientWidth + 1).length")
        check(label + ": เมนูเห็นครบ", cut == 0)
        page.click(".js-fold:visible"); page.wait_for_timeout(900)
        check(label + ": ย่อเมนูแล้วไม่บังรถ", page.evaluate(CLEAR))
        r = page.evaluate(TOAST); check(label + ": ข้อความเตือนไม่ทับอะไร สีตามธีม", r["shown"] and r["theme"] and not r["hit"], str(r))
        if label == "แนวนอน":
            cdp, sides = ctx.new_cdp_session(page), []
            for left in (0, 33):                                   # รูกล้องอยู่ขวา แล้วหมุนกลับมาอยู่ซ้าย
                cdp.send("Emulation.setSafeAreaInsetsOverride", {"insets": {"left": left, "top": 0, "right": 33 - left, "bottom": 0}})
                page.wait_for_timeout(900)
                r = page.evaluate("""() => ['#map', '#sheet', '.banner', '#speedBtn', '.fabs'].map(q => { const b = document.querySelector(q).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })""")
                sides.append([[b[0], b[2]] for b in r])
            check("แนวนอน: หมุนจอข้างไหนเมนูก็อยู่ที่เดิม", sides[0] == sides[1], str(sides[0]))
            check("แนวนอน: ปุ่มขวาพ้นรูกล้อง", max(b[2] for b in r[1:]) <= w - 33)
            check("แนวนอน: แผนที่เต็มถึงขอบจอ แผงพ้นรูกล้อง", r[0] == [0, 0, w, h] and min(b[0] for b in r[1:]) >= 33, str(r[:2]))
            me = page.locator(".me-icon").bounding_box()
            check("แนวนอน: รถอยู่กลางจอ", abs(me["x"] + me["width"] / 2 - w / 2) < 12, str(me))
            check("แนวนอน: แผงอยู่ล่าง", r[1][3] == h and r[1][1] > h / 2)
            check("แนวนอน: ป้าย แผง ปุ่ม ไม่ทับกัน", not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for i, a in enumerate(r[1:]) for b in r[2 + i:]))
            page.click("#speedBtn"); page.wait_for_timeout(300)
            check("แนวนอน: กล่องความเร็วไม่บังรถ", page.evaluate(CLEAR)); page.click("#simClose")
            page.mouse.click(w * .72, h * .3); page.wait_for_selector("#pick", state="visible"); page.wait_for_timeout(900)
            check("แนวนอน: การ์ดจุดแวะไม่บังรถ", page.evaluate(CLEAR))
        ctx.close()

    ctx = browser.new_context(viewport={"width": 390, "height": 844}); ctx.route("**/*", handle)
    page = open_route(ctx, errors, {"simKmh": 80, "simX": 10})
    page.click(".chip >> text=ที่พัก"); page.wait_for_selector("#results .row-btn >> text=โรงแรมทดสอบ")
    check("ที่พักไม่ปนบ้านพักราชการ", page.locator("#results .row-btn").count() == 1)
    page.click(".chip >> text=ปั๊มน้ำมัน"); page.click("#results .row-btn >> text=ปั๊มทดสอบ"); page.wait_for_selector(".route-card", state="visible"); page.wait_for_timeout(1200)
    box = page.locator(".map-wrap").bounding_box()
    page.mouse.click(box["x"] + box["width"] * .4, box["y"] + box["height"] * .6)
    page.click("#pickStop"); page.wait_for_timeout(1500)
    page.wait_for_selector("#simBtn", state="visible")
    check("แตะแผนที่เพื่อเพิ่มจุดแวะ", page.evaluate("!$('#view-route .stop-row').prop('hidden')"))
    page.click("#simBtn")
    page.wait_for_selector("#view-arrived", state="visible", timeout=60000)
    check("แวะแล้วไปถึงปลายทาง", True)
    check("บอกข้างของปลายทางถูก", "ซ้ายมือ" in page.inner_text("#arrSide"), page.inner_text("#arrSide"))
    check("จำลองจบ: ปุ่มบอกว่ากลับไปหน้าเส้นทาง", page.inner_text("#arrDone") == "กลับไปหน้าเส้นทาง")
    state = """() => ({ mode: $('.view:visible').attr('id'), name: $('#destName').text(), stop: !$('#view-route .stop-row').prop('hidden'), cards: $('#routeList .route-card').length,
      ready: $('#startBtn').is(':visible'), at: [__me.getLngLat().lng, __me.getLngLat().lat], bearing: Math.round(__me._map.getBearing()) })"""
    home = lambda s: abs(s["at"][0] - LNG) < 1e-5 and abs(s["at"][1] - LAT) < 1e-5 and s["bearing"] == 0
    page.click("#arrDone"); page.wait_for_timeout(1500); r = page.evaluate(state)
    check("จำลองจบ: กลับหน้าเส้นทาง ปลายทางและจุดแวะยังอยู่", r["mode"] == "view-route" and r["name"] == "ปั๊มทดสอบ" and r["stop"] and r["cards"] > 0 and r["ready"] and home(r), str(r))
    page.click("#simBtn"); page.wait_for_timeout(2500); page.click("#stopBtn"); page.wait_for_timeout(1500); q = page.evaluate(state)
    check("ออกกลางการจำลอง: กลับหน้าเส้นทางเดิม", q == r and home(q), str(q))
    page.click("#simBtn"); page.wait_for_timeout(1500); page.evaluate("$('.js-stop-del').first().trigger('click')"); page.wait_for_timeout(1500); page.click("#stopBtn"); page.wait_for_timeout(1500); q = page.evaluate(state)
    check("ลบจุดแวะระหว่างจำลอง: กลับมาแล้วไม่โผล่อีก", q["mode"] == "view-route" and not q["stop"] and q["cards"] > 0 and q["ready"], str(q))
    page.click("#startBtn"); page.wait_for_timeout(1000); page.click("#stopBtn"); page.wait_for_timeout(1000)
    check("ออกจากการนำทางจริง: กลับหน้าแรกเหมือนเดิม", page.evaluate(state)["mode"] == "view-idle")
    ctx.close()

    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": LAT, "longitude": LNG}); ctx.route("**/*", handle)
    page = ctx.new_page(); page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("navigator.permissions.query = async () => ({ state: 'prompt' })")
    page.goto("http://localhost/"); page.wait_for_selector("#geoBtn", state="visible")
    check("เปิดครั้งแรกยังไม่ขอตำแหน่ง", page.inner_text("#geoBtn").strip() == "เปิดตำแหน่งของฉัน")
    page.evaluate("""() => { const e = new Event('beforeinstallprompt'); e.prompt = () => {}; e.userChoice = Promise.resolve({ outcome: 'dismissed' }); dispatchEvent(e); }""")
    page.wait_for_selector("#installBtn", state="visible"); page.wait_for_timeout(400)
    check("ยังไม่ติดตั้งมี popup ชวนติดตั้ง", True)
    page.click("#installBtn"); page.wait_for_selector("#installModal", state="hidden")
    ctx.grant_permissions(["geolocation"]); page.click("#geoBtn")
    page.wait_for_function("$('#hereTitle').text() === 'ตำแหน่งของคุณ'")
    ctx.set_geolocation({"latitude": LAT, "longitude": LNG, "accuracy": 80})
    page.wait_for_function("$('#hereAcc').text().includes('±80 ม.') && $('#hereAcc').hasClass('warn')")
    check("เตือนเมื่อ GPS ไม่แม่น", True)
    page.reload(); page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'")
    check("เคยอนุญาตแล้วหาตำแหน่งเอง", page.locator("#geoBtn").is_hidden())
    ctx.close()

    def popup(name, want, ua="", apps="[]", seed="", w=390, h=844, gps="setTimeout(() => bad({ code: 2 }), 300)"):
        """Android: popup ต้องขึ้นเองทันทีเมื่อยังไม่ติดตั้ง และเป็นการ์ดลอย ไม่ชนขอบจอ"""
        c = browser.new_context(viewport={"width": w, "height": h}, user_agent=ANDROID + ua); c.route("**/*", handle)
        g = c.new_page(); g.on("pageerror", lambda e: errors.append(str(e)))
        g.add_init_script("""navigator.getInstalledRelatedApps = async () => { await new Promise(r => setTimeout(r, 100)); return %s; }; navigator.permissions.query = async () => ({ state: 'prompt' });
          navigator.geolocation.getCurrentPosition = () => {};
          navigator.geolocation.watchPosition = (ok, bad) => { %s; return 1; }; %s""" % (apps, gps, seed))
        g.goto("http://localhost/"); g.wait_for_function("window.jQuery && $('.view:visible').length"); g.wait_for_timeout(1500)
        r = g.evaluate("""() => { const b = document.querySelector('#installModal .modal-content').getBoundingClientRect();
          return { on: $('#installModal').is('.show'), gap: Math.min(b.left, innerWidth - b.right, b.top, innerHeight - b.bottom) }; }""")
        check(name, r["on"] == want and (not want or r["gap"] >= 8), str(r)); c.close()

    popup("Android ยังไม่ติดตั้ง popup ขึ้นเอง ไม่ชนขอบ", True)
    popup("popup ไม่ล้นจอแคบ", True, w=320, h=568)
    popup("popup ไม่ล้นแนวนอน", True, w=740, h=360)
    popup("ติดตั้งแล้ว popup ไม่ขึ้น", False, apps="[{ platform: 'webapp' }]")
    popup("เปิดใน LINE popup ไม่ขึ้น", False, ua=" Line/15.0.0/IAB")
    popup("รอกล่องขอตำแหน่งอยู่ popup ไม่ซ้อน", False, seed="localStorage.setItem('nav-geo-ok', 'true');", gps="")
    popup("หา GPS ไม่สำเร็จ popup ยังขึ้น", True, seed="localStorage.setItem('nav-geo-ok', 'true');")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": LAT, "longitude": LNG, "accuracy": 8}, permissions=["geolocation"]); ctx.route("**/*", handle)
    page = ctx.new_page(); page.on("pageerror", lambda e: errors.append(str(e))); page.add_init_script(SPY); page.goto("http://localhost/")
    page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'")
    page.evaluate("dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute', { alpha: 0, absolute: true }))"); page.wait_for_timeout(400)
    page.click(".chip >> nth=0"); page.click("#results .row-btn >> text=ปั๊มทดสอบ"); page.wait_for_selector(".route-card", state="visible")
    page.click("#startBtn"); page.wait_for_selector("#view-nav", state="visible")
    ctx.set_geolocation({"latitude": LAT + 3 * M_LAT, "longitude": LNG, "accuracy": 8}); page.wait_for_timeout(1500)
    ang = page.evaluate("__me.getRotation()")
    check("ยังไม่ออกรถ ลูกศรชี้ตามเส้นทาง", abs((ang - 90 + 540) % 360 - 180) < 5, "%.0f องศา (ถนนไปทางตะวันออก 90)" % ang)
    for m in (10, 20, 30):
        ctx.set_geolocation({"latitude": LAT, "longitude": LNG - m * M_LNG, "accuracy": 8}); page.wait_for_timeout(1000)
    ang = page.evaluate("__me.getRotation()")
    check("ขับสวนทาง ลูกศรชี้ทิศที่ไปจริง", abs((ang - 270 + 540) % 360 - 180) < 15, "%.0f องศา (ตะวันตก 270)" % ang)
    ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": LAT, "longitude": LNG, "accuracy": 8}, permissions=["geolocation"]); ctx.route("**/*", handle)
    page = ctx.new_page(); page.on("pageerror", lambda e: errors.append(str(e))); page.add_init_script(SPY); page.goto("http://localhost/")
    page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'"); page.wait_for_timeout(800)
    north = "(__me._map.getBearing() + 360) % 360"
    needle = "(() => { const m = /rotate\\((-?[\\d.]+)/.exec(document.querySelector('#needle').style.transform); return m ? ((-m[1] % 360) + 360) % 360 : 0; })()"
    on = "$('#compassBtn').hasClass('active')"
    page.click("#compassBtn"); page.wait_for_timeout(2300)
    check("ไม่มีเข็มทิศ: บอกผู้ใช้และไม่ค้าง", not page.evaluate(on) and "อ่านเข็มทิศ" in page.inner_text("#toastText"))
    page.evaluate("""() => { window.__o = { alpha: 270, beta: 0, gamma: 0 };
      }"""); page.evaluate(FEED)
    for a, want in ((270, 90), (10, 350), (350, 10), (180, 180)):
        page.evaluate("a => { __o.alpha = a; }", a); page.wait_for_timeout(500); b = page.evaluate(needle)
        check("ยังไม่แตะ หันไป %d องศา N ชี้เหนือจริง แผนที่นิ่ง" % want, abs((b - want + 540) % 360 - 180) < 1 and page.evaluate(north) == 0, "%.0f" % b)
    page.evaluate("__o.alpha = 270"); page.wait_for_timeout(500)
    d = page.evaluate("""() => { const b = document.querySelector('#compassBtn').getBoundingClientRect(), o = {};
      document.querySelectorAll('#needle text').forEach(t => { const r = t.getBoundingClientRect(); o[t.textContent] = [r.x + r.width / 2 - b.x - b.width / 2, r.y + r.height / 2 - b.y - b.height / 2, r.width]; }); return o; }""")
    check("หันตะวันออก: E อยู่บน N ซ้าย S ขวา W ล่าง", d["E"][1] < -10 and d["N"][0] < -10 and d["S"][0] > 10 and d["W"][1] > 10, str({k: [round(x) for x in v] for k, v in d.items()}))
    page.click("#compassBtn")
    for name, o, want in (("วางราบ หันตะวันออก", "{alpha: 270, beta: 0, gamma: 0}", 90), ("ตั้งตรง หันใต้", "{alpha: 180, beta: 90, gamma: 0}", 180), ("เอียงในที่ยึด หันตะวันตก", "{alpha: 90, beta: 65, gamma: 0}", 270)):
        page.evaluate("window.__o = " + o); page.wait_for_timeout(1300); b = page.evaluate(north)
        check("เข็มทิศ: " + name, abs((b - want + 540) % 360 - 180) < 4 and abs((page.evaluate(needle) - want + 540) % 360 - 180) < 1 and page.evaluate(on), "%.0f องศา" % b)
    ctx.set_geolocation({"latitude": LAT + 4 * M_LAT, "longitude": LNG, "accuracy": 8}); page.wait_for_timeout(900)
    check("เข็มทิศ: GPS ขยับแล้วแผนที่ยังหันตาม", abs(page.evaluate(north) - 270) < 4)
    page.click("#compassBtn"); page.wait_for_timeout(900)
    check("แตะเข็มทิศซ้ำ ทิศเหนืออยู่บน", page.evaluate(north) in (0, 360) and not page.evaluate(on))
    before = page.evaluate("JSON.stringify([__me._map.getCenter(), __me._map.getZoom(), __me._map.getBearing()])")
    page.evaluate("__o = { alpha: 270, beta: 0, gamma: 0 }"); box = page.locator("#compassBtn").bounding_box()
    page.mouse.move(box["x"] + 28, box["y"] + 28); page.mouse.down(); page.wait_for_timeout(900); page.mouse.up(); page.wait_for_timeout(700)
    check("กดค้าง: เปิดเข็มทิศเต็มจอ บอกทิศถูก", page.is_visible("#compassModal") and page.inner_text("#cpDeg") == "90°" and page.inner_text("#cpDir") == "ทิศตะวันออก", page.inner_text("#cpDeg"))
    d = page.evaluate("""() => { const c = document.querySelector('.cp-dial').getBoundingClientRect(), n = document.querySelector('.cp-dial .n').getBoundingClientRect(); return [n.x + n.width / 2 - c.x - c.width / 2, n.y + n.height / 2 - c.y - c.height / 2]; }""")
    check("กดค้าง: หันตะวันออก N อยู่ซ้าย", d[0] < -90 and abs(d[1]) < 3, str(d))
    check("เข็มทิศ: ไม่แจ้งว่าเพี้ยนเมื่อเครื่องไม่ได้บอก", page.inner_text("#cpHint") == "" and page.inner_text("#cpHelp") == "ทิศไม่ตรง?")
    page.click("#cpHelp summary"); page.wait_for_timeout(400)
    check("เข็มทิศ: แตะแล้วเห็นวิธีแก้ และไม่ถูกปิดเอง", "เลข 8" in page.inner_text("#cpHelp"))
    acc = "n => { const e = new Event('deviceorientation'); e.webkitCompassHeading = 90; e.webkitCompassAccuracy = n; clearInterval(window.__t); return new Promise(r => setTimeout(() => { dispatchEvent(e); r(document.querySelector('#cpHint').textContent); }, 150)); }"
    check("เข็มทิศ iPhone: บอกความคลาดเคลื่อนจริง", page.evaluate(acc, 12) == "คลาดเคลื่อนประมาณ ±12°" and page.evaluate(acc, -1) == "เข็มทิศยังไม่แม่น")
    ctx.grant_permissions(["clipboard-read", "clipboard-write", "geolocation"]); clip = "navigator.clipboard.readText()"; got = []
    for q in ("#cpPos", "#cpDms"):
        b = page.locator(".cp-copy", has=page.locator(q)).bounding_box(); page.mouse.move(b["x"] + 90, b["y"] + 20); page.mouse.down(); page.wait_for_timeout(700); page.mouse.up(); page.wait_for_timeout(200)
        got.append(page.evaluate(clip) == page.inner_text(q) and page.inner_text("#cpCopied") == "คัดลอกแล้ว")
    lat, lng = map(float, page.inner_text("#cpPos").split(", ")); import re
    n = list(map(float, re.findall(r"[\d.]+", page.inner_text("#cpDms"))))
    check("พิกัด: Lat Lon กับแบบองศาตรงกัน", len(n) == 6 and abs(n[0] + n[1] / 60 + n[2] / 3600 - lat) < 2e-5 and abs(n[3] + n[4] / 60 + n[5] / 3600 - lng) < 2e-5, page.inner_text("#cpDms"))
    check("พิกัด: กดค้างแล้วคัดลอกได้ทั้งสองแบบ", all(got), str(got))
    page.evaluate(FEED)
    page.click("#compassModal .btn-close"); page.wait_for_timeout(600)
    check("ปิดเข็มทิศ: แผนที่เหมือนเดิม และไม่นับเป็นการแตะ", not page.is_visible("#compassModal") and not page.evaluate(on) and before == page.evaluate("JSON.stringify([__me._map.getCenter(), __me._map.getZoom(), __me._map.getBearing()])"))
    page.click("#compassBtn"); page.wait_for_timeout(1700)
    check("ปิดเข็มทิศแล้วแตะปกติยังใช้ได้", page.evaluate(on) and page.inner_text("#toastText") == "แผนที่หมุนตามโทรศัพท์")
    ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": LAT, "longitude": LNG, "accuracy": 8}, permissions=["geolocation"]); ctx.route("**/*", handle)
    page = ctx.new_page(); page.on("pageerror", lambda e: errors.append(str(e))); page.goto("http://localhost/")
    page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'"); page.wait_for_timeout(500)
    saved = "Object.keys(JSON.parse(localStorage.getItem('nav-places') || '{}')).sort().join()"; home, work = (".quick-%s[data-place=" + k + "]" for k in ("home", "work"))
    page.click(home % "go"); page.click("#idleHint button"); page.click(".chip >> nth=0"); page.click("#results .row-btn >> nth=0"); page.wait_for_timeout(500)
    check("บ้าน: ยกเลิกแล้วเลือกที่อื่น ไม่ถูกบันทึกเป็นบ้าน", page.evaluate(saved) == "" and page.is_visible("#view-route"))
    page.reload(); page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'"); page.wait_for_timeout(500)
    page.click(work % "go"); waiting = page.inner_text(work % "go"); page.click(work % "go"); page.click(".chip >> nth=0"); page.click("#results .row-btn >> nth=0"); page.wait_for_timeout(500)
    check("ที่ทำงาน: กดซ้ำแล้วยกเลิก เลือกหมุดอื่นได้ตามปกติ", "แตะยกเลิก" in waiting and page.evaluate(saved) == "" and page.is_visible("#view-route"), waiting)
    page.reload(); page.wait_for_function("window.jQuery && $('#hereTitle').text() === 'ตำแหน่งของคุณ'"); page.wait_for_timeout(500)
    for q in (home, work):
        page.click(q % "go"); page.click(".chip >> nth=0"); page.click("#results .row-btn >> nth=0"); page.wait_for_timeout(500)
    both = page.evaluate(saved); page.click(home % "edit"); page.wait_for_timeout(500); page.click("#placeDel"); page.wait_for_timeout(600)
    check("บ้าน: ลบได้ และที่ทำงานยังอยู่", both == "home,work" and page.evaluate(saved) == "work" and "แตะเพื่อตั้งค่า" in page.inner_text(home % "go") and not page.is_visible(home % "edit"), both)
    page.click(work % "edit"); page.wait_for_timeout(500); page.click("#placeMove"); page.wait_for_timeout(600)
    check("ที่ทำงาน: เปลี่ยนตำแหน่งได้", "ที่ทำงาน" in page.inner_text("#idleHint") and page.evaluate(saved) == "work")
    page.click(work % "go"); page.wait_for_timeout(300)
    check("ที่ทำงาน: กดซ้ำตอนเปลี่ยนตำแหน่ง ค่าเดิมยังอยู่และไม่เริ่มเส้นทาง", page.evaluate(saved) == "work" and page.locator(".quick-go.wait").count() == 0 and not page.is_visible("#view-route"))
    page.reload(); page.wait_for_function("window.jQuery && $('.quick-go').length"); page.wait_for_timeout(500)
    check("บ้าน: รีเฟรชแล้วยังถูกลบอยู่", "แตะเพื่อตั้งค่า" in page.inner_text(home % "go") and page.is_visible(work % "edit")); ctx.close()
    check("ไม่มีข้อผิดพลาดในหน้าเว็บ", not errors, "; ".join(errors[:3]))
    browser.close()

print("\nผ่านทั้งหมด" if not failed else "\nไม่ผ่าน %d ข้อ: %s" % (len(failed), ", ".join(failed)))
sys.exit(bool(failed))
