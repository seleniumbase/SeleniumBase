from seleniumbase import sb_cdp

# To set proxy, add: proxy="user:pass@host:port"
sb = sb_cdp.Chrome()
sb.goto("https://browserleaks.com/webrtc")
sb.assert_text("No Leak", "#rtc-leak")
sb.highlight("#rtc-leak span.true")
sb.sleep(1)
sb.quit()
