"""Bypass bot-detection with SeleniumBase CDP Mode."""
from seleniumbase import sb_cdp

sb = sb_cdp.Chrome()  # Launch a stealth browser
sb.goto("https://www.planetminecraft.com/account")
sb.type('[name="email"]', "Test123")
sb.type('[name="password"]', "Pass")
sb.click("input#autologin")  # Unchecks checkbox
if sb.is_element_visible("input[disabled]"):
    sb.solve_captcha()  # Enables input button
sb.assert_element('input[name="login"]')
sb.assert_element_not_visible("input[disabled]")
sb.save_screenshot("./downloaded_files/pmc.png")
print("* PNG saved: ./downloaded_files/pmc.png")
sb.sleep(0.5)
sb.quit()
