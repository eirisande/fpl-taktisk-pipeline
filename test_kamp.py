import json
from playwright.sync_api import sync_playwright

URL = "https://www.fotmob.com/matches/coventry-city-vs-arsenal/2tttz6#5795363:tab=stats"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    page = context.new_page()

    # Logg alle JSON/API-kall mot fotmob
    api_kall = []

    def on_response(response):
        u = response.url
        if "fotmob.com" in u and any(k in u for k in ["/api/", "matchDetails", "stats", "_next/data"]):
            api_kall.append((response.status, u))

    page.on("response", on_response)

    print("1. Åpner kampsiden...")
    page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)

    print("\n2. API-kall under sidelasting:")
    for status, u in api_kall:
        print(f"   [{status}] {u}")

    # Sjekk __NEXT_DATA__
    print("\n3. Sjekker __NEXT_DATA__:")
    nd = page.evaluate("""() => {
        const el = document.getElementById('__NEXT_DATA__');
        return el ? JSON.parse(el.textContent) : null;
    }""")
    if nd:
        props = (nd.get("props") or {}).get("pageProps") or {}
        content = props.get("content") or {}
        stats = content.get("stats")
        print("   content.stats type:", type(stats).__name__, "verdi:", json.dumps(stats)[:300])

        # Søk rekursivt etter nøkkelen 'expected_goals' i hele pageProps
        treff = []
        def sok(obj, sti=""):
            if len(treff) >= 10:
                return
            if isinstance(obj, dict):
                for k, v in obj.items():
                    ny_sti = f"{sti}.{k}" if sti else k
                    if "expected_goals" in str(k).lower() or k == "expected_goals":
                        treff.append((ny_sti, str(v)[:120]))
                    sok(v, ny_sti)
            elif isinstance(obj, list):
                for i, v in enumerate(obj[:50]):
                    sok(v, f"{sti}[{i}]")

        sok(props)
        print("   Treff på 'expected_goals' i __NEXT_DATA__:")
        for sti, val in treff:
            print(f"     - {sti} = {val}")
    else:
        print("   Fant ingen __NEXT_DATA__")

    # Prøv å klikke på Stats-fanen eksplisitt
    api_kall.clear()
    print("\n4. Klikker på Stats-fanen (hvis synlig)...")
    try:
        btn = page.get_by_role("button", name="Stats").first
        if btn.is_visible():
            btn.click()
            page.wait_for_timeout(3000)
        else:
            tab = page.get_by_text("Stats", exact=True).first
            if tab.is_visible():
                tab.click()
                page.wait_for_timeout(3000)
    except Exception as e:
        print("   Kunne ikke klikke Stats:", e)

    print("   Nye API-kall etter klikk:")
    for status, u in api_kall:
        print(f"   [{status}] {u}")

    # Sjekk synlig tekst på siden
    tekst = page.inner_text("body")
    print("\n5. Sjekker synlig tekst på siden:")
    for sokeord in ["Expected goals", "xG", "Big chances", "Touches in opposition box"]:
        pos = tekst.find(sokeord)
        if pos != -1:
            utdrag = tekst[max(0, pos - 20):pos + 80].replace("\n", " | ")
            print(f"   Fant '{sokeord}': {utdrag}")
        else:
            print(f"   Fant IKKE '{sokeord}'")

    browser.close()
