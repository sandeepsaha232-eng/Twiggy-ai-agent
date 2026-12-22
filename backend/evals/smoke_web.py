"""Optional browser verification (pip install playwright; playwright install chromium).
Run with a local server. CHROMIUM_PATH may select an existing Chromium binary."""
import argparse
import os
from playwright.sync_api import sync_playwright

def run(url):
    with sync_playwright() as p:
        options={"headless":True}
        if os.getenv("CHROMIUM_PATH"):
            options.update(executable_path=os.environ["CHROMIUM_PATH"],args=["--no-sandbox","--no-proxy-server","--disable-dev-shm-usage","--disable-gpu","--no-zygote"])
        browser=p.chromium.launch(**options)
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url.rstrip("/") + "/genie",wait_until="domcontentloaded")
        page.get_by_role("button",name="Try demo account").click()
        page.wait_for_function("document.querySelector('#auth-dialog').open === false")
        page.locator("#message").fill("Order spicy vegetarian food under ₹300 no peanuts")
        page.locator("#send").click()
        page.get_by_role("button",name="Yes, confirm").wait_for(timeout=30000)
        page.get_by_role("button",name="Yes, confirm").click()
        page.get_by_text("Order placed!",exact=False).wait_for(timeout=30000)
        page.locator('[data-pane="orders"]').click()
        page.wait_for_selector("#order-list .feature-card")
        page.locator('[data-pane="portions"]').click()
        page.get_by_role("button",name="Calculate").click()
        page.get_by_text("2 suggested items").wait_for(timeout=10000)
        page.locator('[data-pane="value"]').click()
        page.get_by_role("heading",name="GENIE10").wait_for(timeout=10000)
        page.locator('[data-pane="guardian"]').click()
        page.locator("#guardian-list .feature-card").wait_for(timeout=10000)
        page.locator('[data-pane="feast"]').click()
        page.get_by_role("button",name="Create a group").click()
        page.get_by_role("button",name="Find shared dishes").click()
        page.get_by_role("button",name="Select my portion").first.wait_for(timeout=10000)
        page.get_by_role("button",name="Select my portion").first.click()
        page.get_by_role("button",name="Prepare group cart").click()
        page.wait_for_function("Number(document.querySelector('#cart-count').textContent)>0")
        page.locator('[data-pane="calendar"]').click()
        page.wait_for_selector("#schedule-list")
        page.set_viewport_size({"width":390,"height":844})
        page.locator("#menu-toggle").click()
        page.locator('[data-pane="chat"]').click()
        page.wait_for_function("!document.querySelector('.sidebar').classList.contains('open')")
        page.wait_for_timeout(250)
        assert page.locator("#send").is_visible()
        assert not errors,errors
        print("Browser smoke passed: auth, chat, preview, confirm, history, portions, Value, Guardian, Feast, Calendar navigation and mobile layout; JS errors=0")
        browser.close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--url",default="http://127.0.0.1:8000")
    run(p.parse_args().url)
