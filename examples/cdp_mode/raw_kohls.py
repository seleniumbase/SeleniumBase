from seleniumbase import SB

with SB(uc=True, test=True, locale="en") as sb:
    search = "Mickey Mouse Blanket"
    req_1 = "Mickey"
    req_2 = "Blanket"
    s2 = "+".join(search.split(" "))
    q = "?submit-search=web-regular&search=%s" % s2
    url = "https://www.kohls.com/search.jsp%s" % q
    sb.activate_cdp_mode(ad_block=True)
    sb.goto(url)
    sb.sleep(4.2)
    item_selector = 'div[data-testid*="wallet-wrapper"]'
    if not sb.is_element_present(item_selector):
        item_selector = "li.products_grid"
    for item in sb.find_elements(item_selector):
        if "Sponsored" in item.text:
            item.remove_from_dom()
    sb.remove_elements("#tce-sticky-wrapper")
    sb.remove_elements("li.sponsored-product")
    sb.remove_elements("#tce-dec-ces-3-banner")
    sb.click_if_visible('button[data-offer-action="collapse"]')
    sb.sleep(0.5)
    print('*** Kohls Search for "%s":' % search)
    print('    (Results must contain "%s" and "%s".)' % (req_1, req_2))
    title_selector = "div.prod_nameBlock p"
    if not sb.is_element_present(title_selector):
        title_selector = 'a[class*="sm:text"][href*="/product/"]'
    for item in sb.find_elements(title_selector):
        if item:
            item.flash(color="44CC88")
            title = item.text
            if title:
                if (
                    req_1.lower() in title.lower()
                    and req_2.lower() in title.lower()
                ):
                    print("* " + title)
                    sb.sleep(0.1)
    sb.sleep(1)
