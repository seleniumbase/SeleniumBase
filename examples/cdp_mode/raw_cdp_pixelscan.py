from seleniumbase import sb_cdp

sb = sb_cdp.Chrome(guest=True, ad_block=True)
sb.goto("https://pixelscan.net/fingerprint-check")
sb.remove_element("div.header-promo")
sb.sleep(1.8)
sb.assert_text("No automated behavior", "pxlscn-bot-detection")
sb.assert_text("No masking detected", "pxlscn-fingerprint-masking")
sb.assert_text("consistent", "span.status-success")
sb.sleep(0.5)
sb.highlight("span.status-success")
sb.highlight("pxlscn-fingerprint-masking p")
sb.highlight("pxlscn-bot-detection p")
print("Bot Not Detected")
