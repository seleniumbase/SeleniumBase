from playwright.sync_api import sync_playwright
from seleniumbase import sb_cdp

sb = sb_cdp.Chrome()
endpoint_url = sb.get_endpoint_url()
sb.goto("https://www.apivoid.com/tools/bot-detection-test/")

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(endpoint_url)
    page = browser.contexts[0].pages[0]
    score = page.locator("#scoreNum", has_not_text="—")
    print("Risk score:", score.inner_text())
    score.scroll_into_view_if_needed()
    sb.sleep(1)
