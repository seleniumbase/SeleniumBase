from seleniumbase import sb_cdp
from contextlib import suppress

sb = sb_cdp.Chrome()
sb.goto("https://www.rightmove.co.uk/property-for-sale/London.html")
sb.click_if_visible(".onetrust-close-btn-handler", timeout=2)
sb.sleep(1)
item_selector = '[data-testid*="propertyCard-"]'
soup = sb.get_beautiful_soup()
items = soup.select(item_selector)
print("*** London properties for sale:")
title_selector = '[data-testid="property-address"] address'
price_selector = '[class*="PropertyPrice_price__"]'
unique_item_text = []
num = 0
for item in items:
    with suppress(Exception):
        title = item.select_one(title_selector).get_text()
        price = item.select_one(price_selector).get_text()
        num += 1
        if title.lower() not in unique_item_text:
            unique_item_text.append(title.lower())
            print(f"* <====== {num} ======>")
            print(" " + title)
            print(" (" + price + ")")
print(f"*** {num} total items found!")
sb.quit()
