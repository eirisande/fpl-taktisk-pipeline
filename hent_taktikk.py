import time
import pandas as pd
from playwright.sync_api import sync_playwright

print("Starter Chromium og henter Premier League-data fra FotMob...")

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

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    page = context.new_page()

    # Blokker bilder, fonter og video for lynrask innlasting
    page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,mp4}", lambda route: route.abort())

    league_data = {}

    def handle_response(response):
        if "api/data/leagues" in response.url and "id=47" in response.url and response.status == 200:
            try:
                league_data.update(response.json())
            except Exception:
                pass

    page.on("response", handle_response)
    
    # Bruk domcontentloaded i stedet for networkidle for å unngå timeout på annonser
    page.goto("https://www.fotmob.com/leagues/47/overview/premier-league", wait_until="domcontentloaded", timeout=30000)
    
    # Vent inntil ligadataene er fanget opp (maks 15 sek)
    for _ in range(30):
        if league_data:
            break
        page.wait_for_timeout(500)

    page.remove_listener("response", handle_response)

    all_matches = league_data.get("fixtures", {}).get("allMatches", [])
    if not all_matches:
        all_matches = league_data.get("matches", {}).get("allMatches", [])

    finished_matches = [m for m in all_matches if m.get("status", {}).get("finished") is True]
    print(f"Fant {len(finished_matches)} ferdigspilte kamper. Henter kampdetaljer...")

    for idx, match in enumerate(finished_matches):
        match_id = match["id"]
        page_url = match.get("pageUrl", "")
        if not page_url:
            continue

        match_json = {}

        def handle_match(response):
            if "api/data/matchDetails" in response.url and str(match_id) in response.url and response.status == 200:
                try:
                    match_json.update(response.json())
                except Exception:
                    pass

        page.on("response", handle_match)
        try:
            page.goto(f"https://www.fotmob.com{page_url}", wait_until="domcontentloaded", timeout=15000)
            for _ in range(20):
                if match_json:
                    break
                page.wait_for_timeout(250)
        except Exception as e:
            print(f"Hoppet over kamp {match_id}: {e}")
        finally:
            page.remove_listener("response", handle_match)

        if not match_json:
            continue

        general = match_json.get("general", {})
        h_lag = general.get("homeTeam", {}).get("name")
        a_lag = general.get("awayTeam", {}).get("name")
        if not h_lag or not a_lag:
            continue

        init_lag(h_lag)
        init_lag(a_lag)

        stats_all = match_json.get("content", {}).get("stats", {}).get("Periods", {}).get("All", {}).get("stats", [])
        if not stats_all:
            continue

        xg_h, xg_a = finn_stat(stats_all, "expected_goals")
        xg_op_h, xg_op_a = finn_stat(stats_all, "expected_goals_open_play")
        xg_sp_h, xg_sp_a = finn_stat(stats_all, "expected_goals_set_play")
        bc_h, bc_a = finn_stat(stats_all, "big_chance")
        pass_h, pass_a = finn_stat(stats_all, "accurate_passes")
        cross_h, cross_a = finn_stat(stats_all, "accurate_crosses")
        box_h, box_a = finn_stat(stats_all, "touches_opp_box")

        # Oppdater hjemmelag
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

        # Oppdater bortelag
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

        if (idx + 1) % 20 == 0:
            print(f"Behandlet {idx + 1} av {len(finished_matches)} kamper...")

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

df = pd.DataFrame(rader).sort_values("Lag")
df.to_csv("fotmob_taktikk.csv", index=False)
print("Ferdig! Lagret fotmob_taktikk.csv med", len(df), "lag.")
