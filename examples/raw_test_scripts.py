"""Context Manager Test. Runs with "python". (pytest not needed)"""
from seleniumbase import SB

with SB(uc=True, test=True, use_chromium=True) as sb:
    sb.goto("https://google.com/ncr")
    sb.click_if_visible('button:contains("Accept all")')
    sb.press_keys('[name="q"]', "SeleniumBase on GitHub")
    sb.sleep(0.5)
    sb.press_keys('[name="q"]', "\n")
    sb.sleep(1)
    sb.highlight_if_visible(
        'a[href*="github.com/seleniumbase"]', timeout=3
    )

with SB(test=True, rtf=True, demo=True) as sb:
    sb.goto("seleniumbase.github.io/demo_page")
    sb.type("#myTextInput", "This is Automated")
    sb.assert_text("This is Automated", "#myTextInput")
    sb.assert_text("This Text is Green", "#pText")
    sb.click('button:contains("Click Me")')
    sb.assert_text("This Text is Purple", "#pText")
    sb.click("#checkBox1")
    sb.assert_element_not_visible("div#drop2 img#logo")
    sb.drag_and_drop("img#logo", "div#drop2")
    sb.assert_element("div#drop2 img#logo")
