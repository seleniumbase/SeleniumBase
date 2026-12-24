from seleniumbase import sb_cdp
from contextlib import suppress

sb = sb_cdp.Chrome()
sb.goto("https://www.adidas.com/us/men-shoes")
item_selector = '[data-testid*="product-card-desc"]'
sb.wait_for_element(item_selector)
sb.sleep(1)
soup = sb.get_beautiful_soup()
items = soup.select(item_selector)
print("*** Adidas Search for Men's Shoes:")
title_selector = '[data-testid="product-card-title"]'
price_selector = '[data-testid="main-price"] span:last-of-type'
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
