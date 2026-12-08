from seleniumbase import SB

with SB(uc=True, test=True, locale="en", guest=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://www.bestwestern.com/en_US.html")
    sb.sleep(3)
    sb.click_if_visible(".onetrust-close-btn-handler")
    sb.sleep(1)
    sb.click_if_visible('[aria-label*="Dismiss"]')
    sb.sleep(0.2)
    sb.click("input#destination-selector-desktop")
    sb.sleep(2)
    location = "Palm Springs, CA, USA"
    sb.press_keys("input#destination-selector-desktop", location)
    sb.sleep(1)
    sb.click("#destination-selector-desktop-option-0")
    sb.sleep(1)
    sb.click('button[aria-label="Find a hotel"]')
    sb.sleep(4)
    print("Best Western Hotels in %s:" % location)
    dates = sb.get_text("#custom-picker-input")
    dates = dates.replace("  ", " ")
    print("(Dates: %s)" % dates)
    results = sb.select_all("article.bw-select-hotel-card")
    for i, result in enumerate(results):
        hotel = result.query_selector("h3.bw-select-hotel-card__name")
        price = result.query_selector("span.bw-currency-value")
        if hotel and price:
            print("* %s: %s => %s" % (
                i + 1, hotel.text.strip(), price.text.strip())
            )
