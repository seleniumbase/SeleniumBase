from seleniumbase import SB

with SB(uc=True, test=True, epb=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://www.glassdoor.com/Reviews/index.htm")
    sb.highlight('[data-test="global-nav-glassdoor-logo"]')
    sb.highlight('[data-test="sign-in-button"]')
    sb.highlight('[data-test="search-button"]')
    sb.press_keys('input[aria-label="Company"]', "NASA Goddard\n")
    sb.click_if_visible('[data-test="explore-company-card-link"]', timeout=2)
    sb.sleep(1)
    print(sb.get_page_title())
    sb.save_as_pdf_to_logs()
    sb.save_screenshot_to_logs()
    sb.save_page_source_to_logs()
    print("PDF, PNG, and HTML saved to: ./latest_logs/")
