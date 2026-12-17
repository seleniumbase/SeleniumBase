from seleniumbase import SB

with SB(uc=True, test=True, ad_block=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://www.walmart.com/")
    sb.sleep(1)
    sb.click('input[aria-label="Search"]')
    sb.sleep(1)
    search = "Settlers of Catan Board Game"
    required_text = "Catan"
    sb.press_keys('input[aria-label="Search"]', search + "\n")
    sb.sleep(3.8)
    sb.remove_elements('[data-testid="skyline-ad"]')
    sb.remove_elements('[data-testid="sba-container"]')
    sb.click_if_visible('[data-automation-id="sb-btn-close-mark"]')
    print('*** Walmart Search for "%s":' % search)
    print('    (Results must contain "%s".)' % required_text)
    soup = sb.get_beautiful_soup()
    items = soup.select('[data-item-id]')
    num = 0
    for item in items:
        title_element = item.select_one('[data-automation-id="product-title"]')
        price_element = item.select_one('[data-testid*="product-price"]')
        if title_element and price_element:
            title = title_element.get_text()
            price = price_element.get_text()
            if required_text.lower() in title.lower():
                num += 1
                title = " ".join(title.split()).strip()
                price = price.strip().split("current price ")[-1]
                print(f"* <====== {num} ======>")
                print(" " + title)
                print(" " + price)
    print(f"*** {num} total items found!")
