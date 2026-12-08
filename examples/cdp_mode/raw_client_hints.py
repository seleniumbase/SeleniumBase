from seleniumbase import SB

script = ("""
    async function getClientHints() {
        if (!navigator.userAgentData) {
            console.error("User-Agent Client Hints API is not supported.");
            return null;
        }
        // High-entropy hints
        const hints = [
            "architecture",
            "bitness",
            "brands",
            "formFactors",
            "fullVersionList",
            "mobile",
            "model",
            "platform",
            "platformVersion",
            "wow64",
            "uaFullVersion",
            "fullVersion",
            "deviceMemory",
            "cpuClass"
        ];
        try {
            // Low-entropy hints
            const lowEntropy = {
                brands: navigator.userAgentData.brands,
                mobile: navigator.userAgentData.mobile,
                platform: navigator.userAgentData.platform
            };
            // High-entropy hints
            const highEntropy = (
                await navigator.userAgentData.getHighEntropyValues(
                    hints
                )
            );
            const clientHints = {
                ...lowEntropy,
                ...highEntropy,
                userAgent: navigator.userAgent,
                language: navigator.language,
                languages: navigator.languages,
                hardwareConcurrency: navigator.hardwareConcurrency,
                maxTouchPoints: navigator.maxTouchPoints
            };
            console.log(clientHints);
            return clientHints;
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
