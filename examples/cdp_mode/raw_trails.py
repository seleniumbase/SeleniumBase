from seleniumbase import SB

with SB(uc=True, guest=True, test=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://www.alltrails.com/")
    sb.sleep(4.5)
    sb.hover_element("body")
    sb.sleep(0.5)
    sb.click_if_visible("button.osano-cm-close")
    sb.sleep(0.5)
    search_box = '[role="search"] input'
    search_term = "Thundering Brook Falls"
    sb.click('[aria-haspopup="dialog"]')
    sb.sleep(2)
    sb.press_keys(search_box, search_term + " Trail")
    sb.sleep(2.5)
    sb.click('a span:contains("%s")' % search_term)
    sb.sleep(3.5)
    sb.click('button:contains("more")')
    sb.sleep(0.8)
    print("Description: (%s)\n" % sb.get_text("h1"))
    sb.click_if_visible('#modalBackground [aria-label="Close"]')
    sb.sleep(1.2)
    sb.click_if_visible('#modalBackground button[title="Close"]')
    print(sb.get_text('#overview [class*="_description"]'))
    sb.scroll_to_bottom()
    sb.sleep(0.6)
    sb.click_if_visible('#modalBackground [aria-label="Close"]')
    sb.sleep(1.2)
    summary = '[class*="ReviewSummary"]'
    print("\nReview Summary:\n\n%s" % sb.get_text(summary))
    folder = "images_exported"
    file_name = "thundering_brook_falls.png"
    sb.scroll_to_top()
    sb.sleep(0.6)
    sb.click_visible_elements('button[title="Close"]')
    sb.sleep(0.3)
    sb.scroll_to_top()
    sb.sleep(1.2)
    sb.save_screenshot(file_name, folder, selector="body")
    print('\n"./%s/%s" was saved!' % (folder, file_name))
    folder = "downloaded_files"
    file_name = "thundering_brook_falls.html"
    sb.save_page_source(file_name, folder)
    print('"./%s/%s" was saved!' % (folder, file_name))
