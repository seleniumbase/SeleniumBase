from playwright.sync_api import sync_playwright
from seleniumbase import sb_cdp

sb = sb_cdp.Chrome(guest=True)
endpoint_url = sb.get_endpoint_url()
sb.goto("https://deviceandbrowserinfo.com/are_you_a_bot")
sb.wait_for_text("You are", "#resultsBotTest", timeout=12)

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(endpoint_url)
    page = browser.contexts[0].pages[0]
    status = page.locator("#resultsBotTest")
    print("Status:", status.inner_text().replace("\n", " "))
    sb.sleep(1)
