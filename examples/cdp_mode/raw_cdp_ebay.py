from seleniumbase import sb_cdp
from contextlib import suppress

sb = sb_cdp.Chrome()
sb.goto("https://www.ebay.com/")
input_box = 'input[title="Search"]'
try:
    sb.click(input_box, timeout=3)
except Exception:
    sb.refresh()
    sb.click(input_box, timeout=3)
sb.sleep(0.5)
search = "Settlers of Catan board game"
required_text = "Catan"
sb.press_keys(input_box, search + "\n")
sb.sleep(2)
print('*** eBay Search for "%s":' % search)
print('    (Results must contain "%s".)' % required_text)
title_selector = "span.default"
status_selector = "span.secondary"
price_selector = "span.medium, span.s-card__price, span.bold"
with suppress(Exception):
    sb.wait_for_element(title_selector, timeout=4)
    sb.wait_for_element(status_selector, timeout=4)
    sb.wait_for_element(price_selector, timeout=4)
sb.sleep(1)
soup = sb.get_beautiful_soup()
items = soup.select("li[data-item-pos]")
num = 0
for item in items:
    with suppress(Exception):
        title = item.select_one(title_selector).get_text()
        status = item.select_one(status_selector).get_text()
        with suppress(Exception):
            price = item.select_one(price_selector).get_text()
        if title:
            if required_text.lower() in title.lower():
                num += 1
                print(f"* <====== {num} ======>")
                print(" " + title)
                print(" " + status + "  (" + price + ")")
print(f"*** {num} total items found!")
