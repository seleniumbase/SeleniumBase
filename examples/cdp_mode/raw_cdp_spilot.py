from seleniumbase import sb_cdp

sb = sb_cdp.Chrome(ad_block=True)
sb.goto("https://stealthpilot.app/checker")
sb.sleep(5)
no_automation = '#area-automation[data-tone="good"]'
sb.highlight(no_automation, timeout=10)
sb.sleep(1)
screenshot_path = "./downloaded_files/spilot.png"
sb.save_screenshot(screenshot_path)
print("Screenshot saved to:", screenshot_path)
