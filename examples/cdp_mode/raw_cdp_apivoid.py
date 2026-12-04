from seleniumbase import sb_cdp

sb = sb_cdp.Chrome()
sb.goto("https://www.apivoid.com/tools/bot-detection-test/")
print("Risk Score:", sb.get_numeric_text("#scoreNum"))
if sb.headed:
    sb.scroll_into_view("#scoreNum")
    sb.sleep(2)  # Slow down for the live demo
sb.save_screenshot("./downloaded_files/apivoid.png")
sb.save_as_pdf("./downloaded_files/pdf_apivoid.pdf")
