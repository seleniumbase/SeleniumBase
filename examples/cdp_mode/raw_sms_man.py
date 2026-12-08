from seleniumbase import SB

with SB(uc=True, test=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://sms-man.com/login")
    sb.sleep(3)
    if not sb.is_element_present('input[type="email"]'):
        sb.solve_captcha()
        sb.sleep(1)
        sb.wait_for_element('[type="email"]', timeout=3)
        sb.sleep(2)
    sb.solve_captcha()
    sb.sleep(2)
