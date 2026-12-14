"""Run docs/test-sheet.md in a real browser and keep the proof (tasks M6.4 and M6.5).

Plays rows 1 to 38 of the test sheet through the React app (client, worker, a second worker and
staff, each in their own browser session), checks the expected result of each row, takes a
screenshot of each, and captures the infrastructure pages: Consul, the Traefik dashboard and
the RabbitMQ management page (before, during and after the story). Everything is written to
docs/proof/run-<date>-<time>/ with a report.md: the test sheet with its Result, Date and Tester
columns filled, and a link to the screenshot of every row.

Setup (once per PC):
    python -m pip install playwright
    python -m playwright install chromium

Run (from the repository root):
    python scripts/capture_proof.py                                  # the local stack
    python scripts/capture_proof.py --site http://<S1 address> --rabbitmq-password <password>

Options: --staff-phone/--staff-password (default: the demo staff of seed_demo.py),
--headed to watch the browser, --slow 300 to slow it down (ms per action).

Each run registers new accounts (random phone numbers), so it can run again on the same
database. Rows 33 to 35 (delete a post or a request) have no button in the app: the script calls
the endpoints of M3.7 and M3.8 with the user's own token and shows the result in the app.
`docker ps` on each PC cannot be captured from here: take it on each PC (M6.5).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit("Playwright is missing: python -m pip install playwright, then "
             "python -m playwright install chromium")

ROOT = Path(__file__).resolve().parent.parent
SHEET = ROOT / "docs" / "test-sheet.md"
TIMEOUT = 15_000  # ms, for one expected text
PASSWORD = "Test-Pass-2026"
DEMO_PASSWORD = "Demo-Pass-2026"
ALGIERS = (36.7538, 3.0588)


# ---------------------------------------------------------------------------------------------
# small helpers


class Check(Exception):
    """An expected result was not seen."""


def png(path: Path, color: tuple[int, int, int], w: int = 480, h: int = 320) -> Path:
    """A small valid PNG photo (a colour gradient), so no photo has to be prepared by hand."""
    rows = []
    for y in range(h):
        shade = y * 60 // h
        pixel = bytes(max(0, min(255, c - shade)) for c in color)
        rows.append(b"\x00" + pixel * w)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
    return path


def phone() -> str:
    return "0556" + "".join(random.choice("0123456789") for _ in range(6))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def sheet_rows() -> dict[int, tuple[str, str, str]]:
    """{row number: (who, step, expected)} read from docs/test-sheet.md."""
    rows = {}
    for line in SHEET.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].isdigit():
            rows[int(cells[0])] = (cells[1], cells[2], cells[3])
    return rows


# ---------------------------------------------------------------------------------------------
# the run


class Run:
    def __init__(self, args, browser, out: Path):
        self.args = args
        self.site = args.site.rstrip("/")
        self.api = self.site + "/api/v1"
        self.browser = browser
        self.out = out
        self.results: list[dict] = []
        self.shot_number = 0
        self.ids: dict[str, int] = {}
        stamp = dt.datetime.now().strftime("%H%M%S")
        self.tag = stamp
        self.client = {"name": "Test Client", "phone": phone(), "password": PASSWORD}
        self.worker = {"name": "Test Worker", "phone": phone(), "password": PASSWORD}
        self.karim = {"name": "Karim Mansouri", "phone": args.karim_phone, "password": args.karim_password}
        self.staff = {"phone": args.staff_phone, "password": args.staff_password}
        self.post_title = f"Bathroom pipes {self.tag}"
        self.request_text = f"Leaking pipe under the sink ({self.tag})"
        self.kouba_text = f"Kitchen tap to replace ({self.tag})"
        photos = out / "photos"
        photos.mkdir(parents=True, exist_ok=True)
        self.photos = [png(photos / f"photo{i + 1}.png", c) for i, c in
                       enumerate([(70, 130, 230), (60, 180, 120), (230, 150, 60), (200, 80, 90)])]
        self.pages = {}

    # -- browser sessions -----------------------------------------------------------------------

    def page(self, who: str):
        if who not in self.pages:
            context = self.browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
            # The app starts in French: the sheet is written for the English texts.
            context.add_init_script("try { localStorage.setItem('lang', 'en') } catch (e) {}")
            context.set_default_timeout(TIMEOUT)
            self.pages[who] = context.new_page()
        return self.pages[who]

    def go(self, page, path: str):
        page.goto(self.site + path, wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle", timeout=TIMEOUT)

    # -- what a person does ---------------------------------------------------------------------

    @staticmethod
    def see(page, text: str, timeout: int = TIMEOUT):
        try:
            page.get_by_text(text, exact=False).first.wait_for(state="visible", timeout=timeout)
        except PlaywrightError:
            raise Check(f'"{text}" is not shown') from None

    @staticmethod
    def not_see(page, text: str):
        page.wait_for_timeout(800)
        if page.get_by_text(text, exact=False).count() and page.get_by_text(text, exact=False).first.is_visible():
            raise Check(f'"{text}" is shown but should not be')

    @staticmethod
    def click(page, name: str, within=None, exact: bool = False):
        scope = within or page
        for role in ("button", "link", "radio"):
            target = scope.get_by_role(role, name=name, exact=exact)
            if target.count():
                target.first.click()
                return
        raise Check(f'no button or link "{name}"')

    @staticmethod
    def card(page, text: str):
        """The article (list card) that contains `text`."""
        cards = page.locator("article").filter(has_text=text)
        try:
            cards.first.wait_for(state="visible", timeout=TIMEOUT)
        except PlaywrightError:
            raise Check(f'no card with "{text}"') from None
        return cards.last

    @staticmethod
    def click_map(page, selector: str = ".location-map"):
        """A click in the middle of the map: the maps start centred on Algiers."""
        box = page.locator(selector).first
        box.wait_for(state="visible")
        box.click(position={"x": box.bounding_box()["width"] / 2, "y": box.bounding_box()["height"] / 2})

    @staticmethod
    def click_map_at(page, selector: str, center: tuple, zoom: int, target: tuple = ALGIERS):
        """A click at `target` on a map that shows `center` at `zoom` (Web Mercator, like Leaflet).
        The worker's map starts on the whole of Algeria (WorkAreaMap.jsx: 28.0, 2.6, zoom 5), so its
        middle is far from Algiers; at zoom 5 one pixel is about 4 km."""
        world = 256 * 2 ** zoom

        def pixel(lat, lng):
            y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
            return (lng + 180) / 360 * world, world / 2 - world * y / (2 * math.pi)

        cx, cy = pixel(*center)
        tx, ty = pixel(*target)
        dx, dy = tx - cx, ty - cy  # where the target is, from the middle of the map
        box = page.locator(selector).first
        box.wait_for(state="visible")
        b = box.bounding_box()
        mx, my = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        # Drag the map (as a person would) until the target is in the middle, then click there.
        while abs(dx) > 1 or abs(dy) > 1:
            sx = max(-(b["width"] - 40), min(b["width"] - 40, -dx))
            sy = max(-(b["height"] - 40), min(b["height"] - 40, -dy))
            page.mouse.move(mx - sx / 2, my - sy / 2)
            page.mouse.down()
            page.mouse.move(mx + sx / 2, my + sy / 2, steps=30)
            # Hold still before letting go: Leaflet keeps gliding (inertia) after a moving release.
            page.wait_for_timeout(400)
            page.mouse.up()
            dx, dy = dx + sx, dy + sy
            page.wait_for_timeout(400)
        page.mouse.click(mx, my)

    def login(self, page, user: dict, expect_ok: bool = True):
        self.go(page, "/login")
        page.get_by_label("Email or Phone Number").fill(user["phone"])
        page.get_by_label("Password", exact=True).fill(user["password"])
        page.get_by_role("button", name="Log In").click()
        if expect_ok:
            page.wait_for_url(re.compile(r"/(client|worker|staff)"), timeout=TIMEOUT)
            page.wait_for_load_state("networkidle")

    def logout(self, page):
        page.get_by_role("button", name="Log out").first.click()
        page.wait_for_load_state("networkidle")

    def register(self, page, user: dict, role: str):
        self.go(page, "/register")
        page.locator(f"input[name=role][value={role}]").check(force=True)
        page.get_by_label("Full name").fill(user["name"])
        page.get_by_label("Email or Phone Number").fill(user["phone"])
        page.get_by_label("Password", exact=True).fill(user["password"])
        page.get_by_role("button", name="Create Account").click()
        page.wait_for_url(re.compile(rf"/{role}"), timeout=TIMEOUT)
        page.wait_for_load_state("networkidle")

    def create_profile(self, page, radius: int = 20):
        self.go(page, "/worker/profile/create")
        # The trades are chips: the checkbox is hidden inside a pill-shaped label.
        page.locator("label").filter(has_text=re.compile(r"^\s*Plumber\s*$")).first.click()
        page.locator("textarea").first.fill("Plumber in Algiers. Pipes, taps and water heaters.")
        self.click_map_at(page, ".work-area-map", center=(28.0, 2.6), zoom=5)
        # The form shows the chosen base ("36.75° N, 3.06° E"): it must be near Algiers.
        shown = page.locator(".form-area").inner_text()
        found = re.search(r"([\d.]+)°\s*N,\s*([\d.]+)°\s*E", shown)
        if not found or abs(float(found[1]) - ALGIERS[0]) > 0.15 or abs(float(found[2]) - ALGIERS[1]) > 0.15:
            raise Check(f"the base location is not near Algiers: {found[0] if found else 'not set'}")
        page.eval_on_selector("#radius", """(el, v) => {
            const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
            set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true }))
            el.dispatchEvent(new Event('change', { bubbles: true })) }""", str(radius))
        page.get_by_role("button", name="Create profile").click()

    def post_request(self, page, text: str, area: str):
        self.go(page, "/client/requests/new")
        page.get_by_label("Trade").select_option(label="Plumber")
        page.locator("textarea").first.fill(text)  # the description, the form's only text box
        page.locator("input[type=file]").first.set_input_files(str(self.photos[3]))
        self.click(page, "Not now")
        self.click_map(page)
        page.get_by_label("General area").fill(area)
        page.get_by_role("button", name="Send for review").click()
        self.see(page, "Your request was sent for review")
        # The id, from the card in My Requests.
        self.go(page, "/client/requests")
        href = self.card(page, text).get_by_role("link", name="View request and applicants").get_attribute("href")
        return int(href.rstrip("/").split("/")[-1])

    def token(self, page) -> str:
        return json.loads(page.evaluate("localStorage.getItem('sanaa.auth')") or "{}").get("access", "")

    def api_call(self, method: str, path: str, token: str) -> tuple[int, str]:
        request = urllib.request.Request(self.api + path, method=method, headers={"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, answer.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    # -- proof -------------------------------------------------------------------------------

    def shot(self, page, name: str) -> str:
        self.shot_number += 1
        file = f"{self.shot_number:02d}-{slug(name)}.png"
        page.wait_for_timeout(400)
        page.screenshot(path=str(self.out / file), full_page=True)
        return file

    def row(self, number: int, who: str, action):
        start = time.time()
        page = self.page(who)
        result, note = "OK", ""
        try:
            extra = action(page)
            if isinstance(extra, str):
                note = extra
        except (Check, PlaywrightError, AssertionError, KeyError) as error:
            result, note = "FAIL", str(error).splitlines()[0][:200]
        try:
            file = self.shot(page, f"row-{number}")
        except PlaywrightError:
            file = ""
        self.results.append({"row": number, "result": result, "note": note, "shot": file})
        mark = "OK  " if result == "OK" else "FAIL"
        print(f"  row {number:>2}  {mark}  {time.time() - start:5.1f}s  {note}")

    # -- infrastructure pages ----------------------------------------------------------------------

    def infra(self, moment: str):
        host = urllib.parse.urlparse(self.site).hostname
        page = self.page("infra")
        files = []
        try:
            page.goto(f"http://{host}:8500/ui/dc1/services", wait_until="load")
            page.wait_for_timeout(2500)
            files.append(self.shot(page, f"consul-services-{moment}"))
        except PlaywrightError as error:
            print("  consul page:", str(error).splitlines()[0])
        try:
            page.goto(f"http://{host}:8081/dashboard/#/http/routers", wait_until="load")
            page.wait_for_timeout(1500)
            files.append(self.shot(page, f"traefik-routers-{moment}"))
        except PlaywrightError as error:
            print("  traefik dashboard:", str(error).splitlines()[0])
        if self.args.rabbitmq_password:
            try:
                base = f"http://{host}:15672"
                page.goto(base + "/", wait_until="load")
                page.wait_for_timeout(1500)
                if page.locator("input[name=username]").count():
                    page.fill("input[name=username]", self.args.rabbitmq_user)
                    page.fill("input[name=password]", self.args.rabbitmq_password)
                    page.locator("input[type=submit], button[type=submit]").first.click()
                    page.wait_for_timeout(2000)
                for view in ("#/", "#/queues", "#/exchanges"):
                    page.goto(base + "/" + view, wait_until="load")
                    page.wait_for_timeout(1500)
                    name = {"#/": "overview", "#/queues": "queues", "#/exchanges": "exchanges"}[view]
                    files.append(self.shot(page, f"rabbitmq-{name}-{moment}"))
            except PlaywrightError as error:
                print("  rabbitmq page:", str(error).splitlines()[0])
        print(f"  infrastructure ({moment}): {len(files)} screenshots")
        return files

    def consul_health(self):
        """The text answer of Consul for each service (M6.5: the different addresses)."""
        host = urllib.parse.urlparse(self.site).hostname
        lines = []
        for name in ("auth", "workers", "jobs", "notifications", "frontend"):
            try:
                with urllib.request.urlopen(f"http://{host}:8500/v1/health/service/{name}?passing", timeout=5) as r:
                    entries = json.load(r)
                lines.append(f"{name}: {len(entries)} passing instance(s)")
                for e in entries:
                    lines.append(f"  {e['Service']['ID']}  {e['Service']['Address']}:{e['Service']['Port']}")
            except (OSError, ValueError) as error:
                lines.append(f"{name}: no answer ({error})")
        (self.out / "consul-health.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("  consul-health.txt written")

    # -- the sheet -------------------------------------------------------------------------------

    def play(self):
        c, w, k, s = self.client, self.worker, self.karim, self.staff

        # A. Accounts
        def r1(p):
            self.register(p, c, "client")
            self.see(p, "Find workers and follow your requests")
        self.row(1, "client", r1)

        def r2(p):
            self.logout(p)
            self.login(p, c)
            self.see(p, "Find workers and follow your requests")
        self.row(2, "client", r2)

        def r3(p):
            self.logout(p)
            self.login(p, {**c, "password": "Wrong-Pass-2026"}, expect_ok=False)
            p.get_by_role("alert").first.wait_for(state="visible")
            if "/login" not in p.url:
                raise Check("not on the login page")
            shot = self.shot(p, "row-3-error")
            self.login(p, c)  # logged in again for the next rows
            return f"error shown ({shot})"
        self.row(3, "client", r3)

        def r4(p):
            self.register(p, w, "worker")
            if "/worker" not in p.url:
                raise Check("not on the worker dashboard")
        self.row(4, "worker", r4)

        # B. Worker profile and portfolio
        def r5(p):
            self.create_profile(p)
            self.see(p, "Your profile was created.")
            self.see(p, "Plumber")
        self.row(5, "worker", r5)

        def r6(p):
            self.go(p, "/worker/profile/posts/new")
            p.get_by_label("Title").fill(self.post_title)
            p.locator("textarea").first.fill("New copper pipes in a bathroom, two days of work.")
            p.locator("input[type=file]").first.set_input_files([str(self.photos[0]), str(self.photos[1])])
            p.get_by_role("button", name="Submit for review").click()
            self.see(p, "Add at least 3 photos (2 added)")
        self.row(6, "worker", r6)

        def r7(p):
            p.locator("input[type=file]").first.set_input_files(str(self.photos[2]))
            p.get_by_role("button", name="Submit for review").click()
            self.see(p, "Your post was sent to staff for review.")
            self.see(p, "Waiting for staff review")
        self.row(7, "worker", r7)

        def r8(p):
            self.login(p, s)
            self.go(p, "/staff/pending")
            self.card(p, self.post_title).get_by_role("link", name="Review").click()
            p.get_by_role("button", name="Approve").click()
            self.see(p, "Post approved. It is now visible to clients.")
        self.row(8, "staff", r8)

        # C. Client request and its moderation
        def r9(p):
            self.ids["request"] = self.post_request(p, self.request_text, "Bab Ezzouar")
            self.see(p, "Waiting for approval")
        self.row(9, "client", r9)
        rid = lambda: self.ids["request"]  # noqa: E731

        def r10(p):
            self.go(p, f"/staff/requests/{rid()}")
            p.locator("textarea").first.fill("Please add the floor and the type of pipe")
            p.get_by_role("button", name="Reject").click()
            self.see(p, "Request rejected. The client will see your reason.")
        self.row(10, "staff", r10)

        def r11(p):
            self.go(p, f"/client/requests/{rid()}")
            self.see(p, "Please add the floor and the type of pipe")
            self.see(p, "Edit and send again")
        self.row(11, "client", r11)

        def r12(p):
            self.click(p, "Edit and send again")
            p.wait_for_url(re.compile(r"/edit$"))
            box = p.locator("textarea").first
            box.wait_for(state="visible")
            box.fill(self.request_text + ", 2nd floor, copper pipe")
            p.get_by_role("button", name="Save and send for review").click()
            self.see(p, "Your request was sent again for review.")
            self.see(p, "Waiting for approval")
        self.row(12, "client", r12)

        def r13(p):
            self.go(p, f"/staff/requests/{rid()}")
            self.see(p, "2nd floor, copper pipe")
            p.get_by_role("button", name="Approve").click()
            self.see(p, "Request approved. Workers of the trade nearby can now see it.")
        self.row(13, "staff", r13)

        self.infra("before-apply")

        # D. Applications
        def r14(p):
            self.go(p, "/worker/nearby")
            card = self.card(p, self.request_text)
            if "Bab Ezzouar" not in card.inner_text():
                raise Check("the area Bab Ezzouar is not on the card")
        self.row(14, "worker", r14)

        def r15(p):
            self.card(p, self.request_text).get_by_role("link", name="View request").click()
            p.get_by_role("button", name="Apply to this request").click()
            self.see(p, "Your application was sent to the client.")
        self.row(15, "worker", r15)
        self.infra("after-apply")  # the event went through RabbitMQ

        def r16(p):
            self.go(p, f"/worker/nearby/{rid()}")
            self.see(p, "Your application")
            self.see(p, "The client has not chosen a worker yet.")
            if p.get_by_role("button", name="Apply to this request").count():
                raise Check("the apply button is still shown")
        self.row(16, "worker", r16)

        def r17(p):
            note = ""
            try:
                self.login(p, k)
            except PlaywrightError:
                # No demo worker on this database: a second worker is registered instead.
                k.update({"name": "Second Worker", "phone": phone(), "password": PASSWORD})
                self.register(p, k, "worker")
                self.create_profile(p)
                self.see(p, "Your profile was created.")
                note = "demo worker not found: a second worker was registered"
            self.go(p, f"/worker/nearby/{rid()}")
            p.get_by_role("button", name="Apply to this request").click()
            self.see(p, "Your application was sent to the client.")
            return note
        self.row(17, "karim", r17)

        def r18(p):
            self.go(p, f"/client/requests/{rid()}")
            self.see(p, "2 applicants")
            card = self.card(p, w["name"])
            if w["phone"] not in card.inner_text():
                raise Check("the applicant's phone is not shown")
            show = card.get_by_role("button", name=re.compile("Show portfolio"))
            if show.count():
                show.first.click()
                self.see(p, self.post_title)
        self.row(18, "client", r18)

        def r19(p):
            card = self.card(p, w["name"])
            card.get_by_role("button", name="Confirm this worker").click()
            p.get_by_role("button", name="Yes, confirm").click()
            self.see(p, "Worker confirmed. You can now call them to arrange the job.")
        self.row(19, "client", r19)

        def r20(p):
            self.go(p, "/worker/applications")
            self.see(p, "Confirmed")
            other = self.page("karim")
            self.go(other, "/worker/applications")
            self.see(other, "Not selected")
            return "second worker: " + self.shot(other, "row-20-second-worker")
        self.row(20, "worker", r20)

        # E. Job done and review
        def r21(p):
            self.go(p, f"/client/requests/{rid()}")
            p.get_by_role("button", name="Mark job as completed").click()
            p.get_by_role("button", name="Yes, it is completed").click()
            self.see(p, "The job is marked as completed.")
            self.see(p, "Rate the worker")
        self.row(21, "client", r21)

        def r22(p):
            self.click(p, "Rate the worker")
            p.get_by_role("radio", name="4 stars").click()
            p.locator("textarea").first.fill("Fast and clean work")
            p.get_by_role("button", name="Send my review").click()
            self.see(p, "Thank you, your review was sent.")
        self.row(22, "client", r22)

        def r23(p):
            self.go(p, f"/client/requests/{rid()}/review")
            self.see(p, "Already reviewed")
        self.row(23, "client", r23)

        def r24(p):
            self.go(p, "/client/workers")
            p.get_by_label("Trade").select_option(label="Plumber")
            self.click(p, "Not now")
            self.click_map(p)
            p.get_by_role("button", name="Search").click()
            self.card(p, w["name"]).get_by_role("link", name="View profile").click()
            self.ids["worker_page"] = p.url
            # The score arrives through RabbitMQ (M4.6): a few seconds after the review.
            for _ in range(10):
                if p.get_by_text("(1 review)").count():
                    break
                p.wait_for_timeout(2000)
                p.reload(wait_until="networkidle")
            self.see(p, "(1 review)")
            self.see(p, "Fast and clean work")
        self.row(24, "client", r24)

        # F. Privacy
        def r25(p):
            self.ids["kouba"] = self.post_request(self.page("client"), self.kouba_text, "Kouba")
            self.go(p, "/worker/nearby")
            self.not_see(p, self.kouba_text)
        self.row(25, "worker", r25)

        def r26(p):
            self.go(p, f"/worker/nearby/{self.ids['kouba']}")
            self.not_see(p, self.kouba_text)
        self.row(26, "worker", r26)

        def r27(p):
            self.go(p, f"/staff/requests/{self.ids['kouba']}")
            self.see(p, "Kouba")
            text = p.locator("main").inner_text()
            for private in (c["phone"], c["name"]):
                if private in text:
                    raise Check(f'"{private}" is shown to staff')
            if p.locator(".leaflet-marker-icon").count():
                raise Check("a map pin (exact position) is shown to staff")
        self.row(27, "staff", r27)

        def r28(p):
            self.go(p, f"/worker/nearby/{rid()}")
            text = p.locator("main").inner_text()
            for private in (c["phone"], c["name"]):
                if private in text:
                    raise Check(f'"{private}" is shown to the worker')
        self.row(28, "worker", r28)

        def r29(p):
            p.goto(self.ids.get("worker_page") or self.site + "/client/workers", wait_until="networkidle")
            if w["phone"] in p.locator("main").inner_text():
                raise Check("the worker's phone is on the public profile")
        self.row(29, "client", r29)

        # G. Languages
        for number, code, rtl in ((30, "AR", True), (31, "FR", False), (32, "EN", False)):
            def lang(p, code=code, rtl=rtl):
                p.get_by_role("radio", name=code).first.click()
                p.wait_for_timeout(500)
                direction = p.evaluate("document.documentElement.dir")
                if (direction == "rtl") != rtl:
                    raise Check(f"page direction is {direction}")
            self.row(number, "client", lang)

        # H. Later rows
        def r33(p):
            self.go(p, "/worker/profile")
            post_id = None
            status, body = self.api_call("GET", "/workers/me/posts?limit=100", self.token(p))
            for post in json.loads(body).get("results", []) if status == 200 else []:
                if post.get("title") == self.post_title:
                    post_id = post["id"]
            if not post_id:
                raise Check("the post was not found in workers/me/posts")
            status, _ = self.api_call("DELETE", f"/workers/me/posts/{post_id}", self.token(p))
            if status != 204:
                raise Check(f"DELETE answered {status}")
            self.go(p, "/worker/profile")
            self.not_see(p, self.post_title)
            return "no delete button in the app yet: DELETE workers/me/posts/{id} with the worker's token (204)"
        self.row(33, "worker", r33)

        def r34(p):
            status, _ = self.api_call("DELETE", f"/requests/{self.ids['kouba']}", self.token(p))
            if status != 204:
                raise Check(f"DELETE answered {status}")
            self.go(p, "/client/requests")
            self.not_see(p, self.kouba_text)
            return "no delete button in the app yet: DELETE requests/{id} with the client's token (204)"
        self.row(34, "client", r34)

        def r35(p):
            status, _ = self.api_call("DELETE", f"/requests/{rid()}", self.token(p))
            if status not in (400, 409):
                raise Check(f"DELETE answered {status}, a refusal was expected")
            self.go(p, "/client/requests")
            self.see(p, self.request_text)
            return f"DELETE requests/{{id}} refused with {status}; the request is still listed"
        self.row(35, "client", r35)

        def r36(p):
            self.go(p, "/client/notifications")
            self.see(p, "A worker applied to your request.")
        self.row(36, "client", r36)

        def r37(p):
            self.go(p, "/worker/notifications")
            self.see(p, "Good news: the client chose you for the job.")
            self.see(p, "You received a new review: 4/5.")
        self.row(37, "worker", r37)

        def r38(p):
            p.goto(self.ids.get("worker_page") or self.site, wait_until="networkidle")
            self.see(p, "(1 review)")
            self.see(p, "Fast and clean work")
            return "the score came through RabbitMQ (review.created -> workers.q), see row 24"
        self.row(38, "client", r38)

        self.infra("after-story")
        self.consul_health()

    # -- report ------------------------------------------------------------------------------

    def report(self, infra_files: list[str]):
        rows = sheet_rows()
        today = dt.date.today().isoformat()
        ok = sum(r["result"] == "OK" for r in self.results)
        lines = [
            f"# Test sheet run, {today} {self.tag[:2]}:{self.tag[2:4]}",
            "",
            f"Site: `{self.site}`. Played by `scripts/capture_proof.py` (rows of `docs/test-sheet.md`).",
            f"Accounts of this run: client `{self.client['phone']}`, worker `{self.worker['phone']}`, "
            f"second worker `{self.karim['phone']}`, staff `{self.staff['phone']}`.",
            "",
            f"**{ok} of {len(self.results)} rows OK.**",
            "",
            "| # | Who | Expected result | Result | Date | Tester | Screenshot |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in self.results:
            who, _, expected = rows.get(r["row"], ("", "", ""))
            result = r["result"] + (f": {r['note']}" if r["note"] else "")
            shot = f"[{r['shot']}]({r['shot']})" if r["shot"] else ""
            lines.append(f"| {r['row']} | {who} | {expected} | {result.replace('|', '/')} | {today} | "
                         f"capture_proof.py | {shot} |")
        lines += ["", "## Infrastructure", ""]
        lines += [f"- [{f}]({f})" for f in infra_files]
        lines += ["- [consul-health.txt](consul-health.txt): the passing instances and their addresses", "",
                  "Not captured here: `docker ps` with the PC name, on each PC (M6.5)."]
        (self.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Run docs/test-sheet.md in a browser and keep the proof.")
    parser.add_argument("--site", default="http://localhost", help="the address of Traefik (default: the local stack)")
    parser.add_argument("--staff-phone", default="0555100000")
    parser.add_argument("--staff-password", default=DEMO_PASSWORD)
    parser.add_argument("--karim-phone", default="0555100011", help="the second worker (demo data)")
    parser.add_argument("--karim-password", default=DEMO_PASSWORD)
    parser.add_argument("--rabbitmq-user", default="sanaa")
    parser.add_argument("--rabbitmq-password", default="", help="for the RabbitMQ screenshots")
    parser.add_argument("--out", default="", help="default: docs/proof/run-<date>-<time>")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    parser.add_argument("--slow", type=int, default=0, help="milliseconds between actions")
    args = parser.parse_args()

    out = Path(args.out) if args.out else ROOT / "docs" / "proof" / dt.datetime.now().strftime("run-%Y%m%d-%H%M")
    out.mkdir(parents=True, exist_ok=True)
    print(f"Site {args.site}  ->  {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, slow_mo=args.slow)
        run = Run(args, browser, out)
        infra = run.infra("start")
        try:
            run.play()
        finally:
            infra += [f for f in sorted(p.name for p in out.glob("*.png")) if re.search(r"(consul|traefik|rabbitmq)", f)
                      and f not in infra]
            ok = run.report(infra)
            browser.close()
    total = len(run.results)
    print(f"\n{ok} of {total} rows OK. Report: {out / 'report.md'}")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
