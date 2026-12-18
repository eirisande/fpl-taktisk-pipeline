import json
from playwright.sync_api import sync_playwright

MATCH_ID = "5795363"
URL = f"https://www.fotmob.com/matches/coventry-city-vs-arsenal/2tttz6#{MATCH_ID}:tab=stats"

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ],
    )
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        locale="nb-NO",
        timezone_id="Europe/Oslo",
        viewport={"width": 1366, "height": 768},
        extra_http_headers={
            "Accept-Language": "nb-NO,nb;q=0.9,en-US;q=0.8,en;q=0.7",
            "Sec-CH-UA": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
            "Sec-CH-UA-Mobile": "?0",
            "Sec-CH-UA-Platform": '"Windows"',
        },
    )

    # Skjul navigator.webdriver
    context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    """)

    page = context.new_page()

    # Fang opp status på matchDetails
    treff = []
    def on_response(response):
        if "matchDetails" in response.url:
            treff.append((response.status, response.url))
            print(f"[RESP] {response.status} -> {response.url}")

    page.on("response", on_response)

    print("1. Åpner kampsiden...")
    page.goto(URL, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(4000)

    # 2. Test direkte fetch() fra samme sidekontekst
    print("\n2. Tester direkte fetch() mot matchDetails...")
    res = page.evaluate("""async (id) => {
        const r = await fetch('/api/data/matchDetails?matchId=' + id, {
            headers: { 'Accept': 'application/json' }
        });
        let hasStats = false;
        if (r.ok) {
            const data = await r.json();
            hasStats = Boolean(data?.content?.stats?.Periods?.All?.stats?.length);
        }
        return { status: r.status, ok: r.ok, hasStats };
    }""", MATCH_ID)
    print("   Resultat:", json.dumps(res))

    browser.close()
