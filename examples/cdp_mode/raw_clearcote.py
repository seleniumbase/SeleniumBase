from seleniumbase import SB

with SB(uc=True, test=True, epb=True) as sb:
    sb.activate_cdp_mode()
    sb.goto("https://www.clearcotelabs.com/audit")
    sb.click('button[aria-label="Marker 1"]')
    sb.press_keys("input", "Audit")
    sb.set_value('input[type="range"]', "100")
    sb.click_and_hold("button[data-interaction-hold]")
    sb.select_option_by_text("select", "Mouse")
    sb.click('button:contains("Run the audit")')
    sb.sleep(6)
    sb.assert_element("div.text-successText", timeout=10)
    try:
        sb.assert_text("100", "div.text-successText", timeout=5)
        sb.highlight("div.text-successText")
        print(" ✅ The browser fingerprint is clean! Score: 100")
    except Exception:
        score = sb.get_text("div.text-successText")
        print(f" ❌ Fingerprint tampering detected! Score: {score}")
    sb.sleep(1)
    folder = "downloaded_files"
    file_name = "c_audit_results.pdf"
    sb.save_as_pdf(file_name, folder)
    print('"./%s/%s" was saved!' % (folder, file_name))
