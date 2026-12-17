from seleniumbase import SB

with SB(uc=True, test=True, mobile=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://gitlab.com/users/sign_in")
    sb.sleep(2)
    sb.solve_captcha()
    # (The rest is for testing and demo purposes)
    sb.assert_text("Username", '[for="user_login"]', timeout=3)
    sb.assert_element('label[for="user_login"]')
    sb.cdp.highlight('button:contains("Sign in")')
    sb.cdp.highlight('h1:contains("GitLab")')
    print("SeleniumBase wasn't detected")
