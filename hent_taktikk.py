import time
import pandas as pd
from playwright.sync_api import sync_playwright

print("Starter Chromium og åpner FotMob...")

lag_stats = {}

def init_lag(navn):
    if navn not in lag_stats:
        lag_stats[navn] = {
            "Kamper": 0,
            "xG_Totalt": 0.0,
            "xGA_Totalt": 0.0,
            "xG_AapentSpill": 0.0,
            "xGA_AapentSpill": 0.0,
            "xG_Dodball": 0.0,
            "xGA_Dodball": 0.0,
            "Store_Sjanser_For": 0,
            "Store_Sjanser_Imot": 0,
            "Pasningsprosent_Snitt": 0.0,
            "Innlegg_For": 0,
            "Innlegg_Imot": 0,
            "Beroringer_IBoksen_For": 0,
            "Beroringer_IBoksen_Imot": 0
        }

def finn_stat(stats_grupper, nokkel):
    for gruppe in stats_grupper:
        for item in gruppe.get("stats", []):
            if item.get("key") == nokkel:
                vals = item.get("stats", [0, 0])
                return vals[0], vals[1]
    return 0, 0

def parse_pct(val):
    s = str(val)
    if "(" in s and "%" in s:
        return float(s.split("(")[1].replace("%)", ""))
    return 0.0

def trekk_ut_stats(match_json):
    content = match_json.get("content") or {}
    stats = content.get("stats") or {}
    periods = stats.get("Periods") or {}
    all_stats = periods.get("All") or {}
    return all_stats.get("stats") or []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,mp4}", lambda route: route.abort())

    league_data = {}

    def handle_response(response):
        url = response.url
        if ("api/data/leagues" in url or "api/leagues" in url) and "id=47" in url and response.status == 200:
            try:
                league_data.update(response.json())
            except Exception:
                pass

    page.on("response", handle_response)
    print("Laster Premier League-oversikt...")
    page.goto("https://www.fotmob.com/leagues/47/overview/premier-league", wait_until="domcontentloaded", timeout=45000)

    for _ in range(40):
        if league_data:
            break
        page.wait_for_timeout(500)

    page.remove_listener("response", handle_response)

    if not league_data:
        print("Prøver direkte fetch() for ligadata...")
        for endpoint in ["/api/data/leagues?id=47", "/api/leagues?id=47"]:
            fetched = page.evaluate("""async (ep) => {
                try {
                    const res = await fetch(ep);
                    if (!res.ok) return null;
                    return await res.json();
                } catch (e) {
                    return null;
                }
            }""", endpoint)
            if fetched:
                league_data.update(fetched)
                break

    if not league_data:
        print("Prøver å lese __NEXT_DATA__ fra siden...")
        next_data = page.evaluate("""() => {
            const el = document.getElementById('__NEXT_DATA__');
            if (!el) return null;
            try {
                return JSON.parse(el.textContent);
            } catch (e) {
                return null;
            }
        }""")
        if next_data:
            page_props = next_data.get("props", {}).get("pageProps", {})
            if page_props.get("fixtures") or page_props.get("matches"):
                league_data.update(page_props)

    if not league_data:
        print("FEIL: Fikk ikke fanget opp ligadata fra FotMob.")
        print("Sidetittel var:", page.title())
        print("URL var:", page.url)
        browser.close()
        exit(1)

    all_matches = (league_data.get("fixtures") or {}).get("allMatches", [])
    if not all_matches:
        all_matches = (league_data.get("matches") or {}).get("allMatches", [])

    finished_matches = [m for m in all_matches if (m.get("status") or {}).get("finished") is True]
    print(f"Fant {len(finished_matches)} ferdigspilte kamper. Henter kampdetaljer...")

    def hent_next_data(page_url):
        for forsok in range(3):
            res = page.evaluate("""async (url) => {
                try {
                    const r = await fetch(url);
                    if (!r.ok) return { ok: false, status: r.status };
                    const html = await r.text();
                    const doc = new DOMParser().parseFromString(html, 'text/html');
                    const el = doc.getElementById('__NEXT_DATA__');
                    if (el) {
                        const nextData = JSON.parse(el.textContent);
                        const props = nextData?.props?.pageProps;
                        if (props) return { ok: true, data: props };
                    }
                    return { ok: false, status: r.status };
                } catch (e) {
                    return { ok: false, error: String(e) };
                }
            }""", page_url)
            if res and res.get("ok"):
                return res
            time.sleep(1.0 * (forsok + 1))
        return res

    def hent_api_data(match_id):
        return page.evaluate("""async (id) => {
            for (const ep of [
                '/api/data/matchDetails?matchId=' + id,
                '/api/matchDetails?matchId=' + id
            ]) {
                try {
                    const r = await fetch(ep);
                    if (r.ok) return { ok: true, data: await r.json(), source: ep };
                } catch (e) {}
            }
            return { ok: false };
        }""", match_id)

    vellykkede = 0
    fra_api_fallback = 0
    feil_http = 0
    feil_mangler_lag = 0
    feil_mangler_stats = 0
    vist_debug = False

    for idx, match in enumerate(finished_matches):
        match_id = match["id"]
        page_url = match.get("pageUrl") or f"/match/{match_id}"

        res = hent_next_data(page_url)
        if not res or not res.get("ok"):
            feil_http += 1
            continue

        match_json = res["data"] or {}
        stats_all = trekk_ut_stats(match_json)

        # Fallback til API hvis NEXT_DATA mangler stats for denne kampen
        if not stats_all:
            api_res = hent_api_data(match_id)
            if api_res and api_res.get("ok"):
                api_json = api_res["data"] or {}
                api_stats = trekk_ut_stats(api_json)
                if api_stats:
                    match_json = api_json
                    stats_all = api_stats
                    fra_api_fallback += 1

        general = match_json.get("general") or {}
        h_lag = (general.get("homeTeam") or {}).get("name")
        a_lag = (general.get("awayTeam") or {}).get("name")

        if not h_lag or not a_lag:
            feil_mangler_lag += 1
        elif not stats_all:
            feil_mangler_stats += 1
            if not vist_debug:
                content = match_json.get("content") or {}
                stats_obj = content.get("stats") or {}
                print(f"DEBUG mangler stats (matchId={match_id}, {h_lag} vs {a_lag}): content_keys={list(content.keys())}, stats_keys={list(stats_obj.keys())}")
                vist_debug = True
        else:
            init_lag(h_lag)
            init_lag(a_lag)

            xg_h, xg_a = finn_stat(stats_all, "expected_goals")
            xg_op_h, xg_op_a = finn_stat(stats_all, "expected_goals_open_play")
            xg_sp_h, xg_sp_a = finn_stat(stats_all, "expected_goals_set_play")
            bc_h, bc_a = finn_stat(stats_all, "big_chance")
            pass_h, pass_a = finn_stat(stats_all, "accurate_passes")
            cross_h, cross_a = finn_stat(stats_all, "accurate_crosses")
            box_h, box_a = finn_stat(stats_all, "touches_opp_box")

            lag_stats[h_lag]["Kamper"] += 1
            lag_stats[h_lag]["xG_Totalt"] += float(xg_h or 0)
            lag_stats[h_lag]["xGA_Totalt"] += float(xg_a or 0)
            lag_stats[h_lag]["xG_AapentSpill"] += float(xg_op_h or 0)
            lag_stats[h_lag]["xGA_AapentSpill"] += float(xg_op_a or 0)
            lag_stats[h_lag]["xG_Dodball"] += float(xg_sp_h or 0)
            lag_stats[h_lag]["xGA_Dodball"] += float(xg_sp_a or 0)
            lag_stats[h_lag]["Store_Sjanser_For"] += int(bc_h or 0)
            lag_stats[h_lag]["Store_Sjanser_Imot"] += int(bc_a or 0)
            lag_stats[h_lag]["Pasningsprosent_Snitt"] += parse_pct(pass_h)
            lag_stats[h_lag]["Innlegg_For"] += int(str(cross_h).split(" ")[0] or 0)
            lag_stats[h_lag]["Innlegg_Imot"] += int(str(cross_a).split(" ")[0] or 0)
            lag_stats[h_lag]["Beroringer_IBoksen_For"] += int(box_h or 0)
            lag_stats[h_lag]["Beroringer_IBoksen_Imot"] += int(box_a or 0)

            lag_stats[a_lag]["Kamper"] += 1
            lag_stats[a_lag]["xG_Totalt"] += float(xg_a or 0)
            lag_stats[a_lag]["xGA_Totalt"] += float(xg_h or 0)
            lag_stats[a_lag]["xG_AapentSpill"] += float(xg_op_a or 0)
            lag_stats[a_lag]["xGA_AapentSpill"] += float(xg_op_h or 0)
            lag_stats[a_lag]["xG_Dodball"] += float(xg_sp_a or 0)
            lag_stats[a_lag]["xGA_Dodball"] += float(xg_sp_h or 0)
            lag_stats[a_lag]["Store_Sjanser_For"] += int(bc_a or 0)
            lag_stats[a_lag]["Store_Sjanser_Imot"] += int(bc_h or 0)
            lag_stats[a_lag]["Pasningsprosent_Snitt"] += parse_pct(pass_a)
            lag_stats[a_lag]["Innlegg_For"] += int(str(cross_a).split(" ")[0] or 0)
            lag_stats[a_lag]["Innlegg_Imot"] += int(str(cross_h).split(" ")[0] or 0)
            lag_stats[a_lag]["Beroringer_IBoksen_For"] += int(box_a or 0)
            lag_stats[a_lag]["Beroringer_IBoksen_Imot"] += int(box_h or 0)

            vellykkede += 1

        if (idx + 1) % 30 == 0 or (idx + 1) == len(finished_matches):
            print(f"Behandlet {idx + 1} av {len(finished_matches)} (OK: {vellykkede}, via API-fallback: {fra_api_fallback}, HTTP-feil: {feil_http}, mangler lag: {feil_mangler_lag}, mangler stats: {feil_mangler_stats})")

        time.sleep(0.25)

    browser.close()

rader = []
for lag, s in lag_stats.items():
    k = s["Kamper"] or 1
    rader.append({
        "Lag": lag,
        "Kamper": s["Kamper"],
        "xG_Totalt": round(s["xG_Totalt"], 2),
        "xGA_Totalt": round(s["xGA_Totalt"], 2),
        "xG_AapentSpill": round(s["xG_AapentSpill"], 2),
        "xGA_AapentSpill": round(s["xGA_AapentSpill"], 2),
        "xG_Dodball": round(s["xG_Dodball"], 2),
        "xGA_Dodball": round(s["xGA_Dodball"], 2),
        "Store_Sjanser_For": s["Store_Sjanser_For"],
        "Store_Sjanser_Imot": s["Store_Sjanser_Imot"],
        "Pasningsprosent_Snitt": round(s["Pasningsprosent_Snitt"] / k, 1),
        "Innlegg_For_Snitt": round(s["Innlegg_For"] / k, 1),
        "Innlegg_Imot_Snitt": round(s["Innlegg_Imot"] / k, 1),
        "Beroringer_IBoksen_For_Snitt": round(s["Beroringer_IBoksen_For"] / k, 1),
        "Beroringer_IBoksen_Imot_Snitt": round(s["Beroringer_IBoksen_Imot"] / k, 1)
    })

if not rader:
    print("FEIL: Ingen kampdata ble hentet. Beholder eksisterende fotmob_taktikk.csv.")
    exit(1)

df = pd.DataFrame(rader).sort_values("Lag")
df.to_csv("fotmob_taktikk.csv", index=False)
print("Ferdig! Lagret fotmob_taktikk.csv med", len(df), "lag.")
