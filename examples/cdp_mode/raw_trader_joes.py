from seleniumbase import SB

with SB(uc=True, test=True) as sb:
    sb.goto("https://www.traderjoes.com/home/search?q=Salmon&section=products")
    sb.click_if_visible('[class*="CookiesAlert"] button', timeout=2)
    sb.click_if_visible('button[aria-label="Close dialog"]', timeout=0.5)
    soup = sb.get_beautiful_soup()
    items = soup.select('article[class*="SearchResultCard"]')
    num = 0
    print('*** Trader Joe\'s search for "Salmon":')
    title_selector = 'a[class*="ResultCard__title"]'
    price_selector = 'div[class*="ProductPrice"]'
    for item in items:
        title_element = item.select_one(title_selector)
        price_element = item.select_one(price_selector)
        if title_element and price_element:
            title = title_element.get_text()
            price = price_element.get_text()
            num += 1
            title = " ".join(title.split()).strip()
            print(f"* <====== {num} ======>")
            print(title)
            print(price)
    print(f"*** {num} total items found!")
