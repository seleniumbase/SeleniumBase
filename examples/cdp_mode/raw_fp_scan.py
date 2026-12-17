from seleniumbase import SB

with SB(uc=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://fingerprint-scan.com/")
    sb.wait_for_text("Fingerprint collected successfully")
    print("Bot score:", sb.get_text('[data-fp-field="bot-score"]'))
    if sb.headed:
        sb.sleep(2)  # Slow down for the live demo
