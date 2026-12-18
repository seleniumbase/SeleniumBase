from seleniumbase import SB

with SB(uc=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://deviceandbrowserinfo.com/are_you_a_bot")
    sb.wait_for_text("You are", "#resultsBotTest", timeout=12)
    print("Status:", sb.get_text("#resultsBotTest"))
    if sb.headed:
        sb.sleep(2)  # Slow down for the live demo
    sb.save_screenshot("./downloaded_files/device_scan.png")
    sb.save_as_pdf("./downloaded_files/pdf_device_scan.pdf")
