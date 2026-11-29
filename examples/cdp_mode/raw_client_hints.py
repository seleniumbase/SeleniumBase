from seleniumbase import SB

script = ("""
    async function getClientHints() {
        // Define the high-entropy hints you want to retrieve
        const hints = [
            "architecture", "bitness", "brands", "formFactors",
            "fullVersionList", "mobile", "model", "platform",
            "platformVersion", "wow64"
        ];
        try {
            const highEntropyValues = (
                await navigator.userAgentData.getHighEntropyValues(hints)
            );
            console.log(highEntropyValues);
            return highEntropyValues;
        } catch (error) {
            console.error("Failed to retrieve high entropy values:", error);
            return null;
        }
    }
    getClientHints();
""")

with SB(uc=True, headless=False) as sb:
    sb.goto("https://example.com")
    print("UC + CDP Mode Client Hints: (Headed)")
    print(sb.evaluate(script))

with SB(uc=True, headless=True) as sb:
    sb.goto("https://example.com")
    print("UC + CDP Mode Client Hints: (Headless)")
    print(sb.evaluate(script))
