import json
import os
import time
import pandas as pd
from playwright.sync_api import sync_playwright

CACHE_FIL = "kamper_cache.json"

print("Starter Chromium og åpner FotMob...")

def last_cache():
    if os.path.exists(CACHE_FIL):
        try:
            with open(CACHE_FIL, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Advarsel: Kunne ikke lese {CACHE_FIL} ({e}), starter med tom cache.")
    return {}

def lagre_cache(cache):
    with open(CACHE_FIL, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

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
        try:
            return float(s.split("(")[1].replace("%)", ""))
        except ValueError:
            return 0.0
    return 0.0

def parse_int(val):
    try:
        return int(str(val).split(" ")[0] or 0)
    except ValueError:
        return 0

def parse_float(val):
    try:
        return float(val or 0)
    except ValueError:
        return 0.0

def trekk_ut_stats(match_json):
    content = match_json.get("content") or {}
    stats = content.get("stats") or {}
    periods = stats.get("Periods") or {}
    all_stats = periods.get("All") or {}
    return all_stats.get("stats") or []

cache = last_cache()
print(f"Lastet cache: {len(cache)} kamper lagret fra før.")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,mp4,css}", lambda route: route.abort())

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
        browser.close()
        exit(1)

    all_matches = (league_data.get("fixtures") or {}).get("allMatches", [])
    if not all_matches:
        all_matches = (league_data.get("matches") or {}).get("allMatches", [])

    finished_matches = [m for m in all_matches if (m.get("status") or {}).get("finished") is True]
    print(f"Fant {len(finished_matches)} ferdigspilte kamper i oversikten.")

    def hent_next_data(page_url):
        clean_url = page_url.split("#")[0]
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
            }""", clean_url)
            if res and res.get("ok"):
                return res
            time.sleep(0.5 * (forsok + 1))
        return res

    fra_cache = 0
    nye_hentet = 0
    feil_http = 0
    feil_mangler_lag = 0
    feil_mangler_stats = 0

    for idx, match in enumerate(finished_matches):
        match_id = str(match["id"])

        # Hopp over kamper som allerede er lagret permanent i cachen
        if match_id in cache:
            fra_cache += 1
            continue

        page_url = match.get("pageUrl") or f"/match/{match_id}"
        res = hent_next_data(page_url)
        if not res or not res.get("ok"):
            feil_http += 1
            continue

        match_json = res["data"] or {}
        stats_all = trekk_ut_stats(match_json)
        general = match_json.get("general") or {}
        h_lag = (general.get("homeTeam") or {}).get("name")
        a_lag = (general.get("awayTeam") or {}).get("name")

        if not h_lag or not a_lag:
            feil_mangler_lag += 1
        elif not stats_all:
            feil_mangler_stats += 1
        else:
            xg_h, xg_a = finn_stat(stats_all, "expected_goals")
            xg_op_h, xg_op_a = finn_stat(stats_all, "expected_goals_open_play")
            xg_sp_h, xg_sp_a = finn_stat(stats_all, "expected_goals_set_play")
            bc_h, bc_a = finn_stat(stats_all, "big_chance")
            pass_h, pass_a = finn_stat(stats_all, "accurate_passes")
            cross_h, cross_a = finn_stat(stats_all, "accurate_crosses")
            box_h, box_a = finn_stat(stats_all, "touches_opp_box")

            cache[match_id] = {
                "h_lag": h_lag,
                "a_lag": a_lag,
                "xg_h": parse_float(xg_h),
                "xg_a": parse_float(xg_a),
                "xg_op_h": parse_float(xg_op_h),
                "xg_op_a": parse_float(xg_op_a),
                "xg_sp_h": parse_float(xg_sp_h),
                "xg_sp_a": parse_float(xg_sp_a),
                "bc_h": parse_int(bc_h),
                "bc_a": parse_int(bc_a),
                "pass_h_pct": parse_pct(pass_h),
                "pass_a_pct": parse_pct(pass_a),
                "cross_h": parse_int(cross_h),
                "cross_a": parse_int(cross_a),
                "box_h": parse_int(box_h),
                "box_a": parse_int(box_a),
            }
            nye_hentet += 1

        time.sleep(0.15)

    browser.close()

print(f"Status: {fra_cache} fra cache, {nye_hentet} nye hentet, {feil_http} HTTP-feil, {feil_mangler_lag} mangler lag, {feil_mangler_stats} mangler stats.")
print(f"Totalt i cache nå: {len(cache)} kamper.")

if nye_hentet > 0 or not os.path.exists(CACHE_FIL):
    lagre_cache(cache)
    print(f"Lagret oppdatert {CACHE_FIL}.")

# Bygg alltid fotmob_taktikk.csv fra alle kamper i cachen
for m in cache.values():
    h_lag = m["h_lag"]
    a_lag = m["a_lag"]
    init_lag(h_lag)
    init_lag(a_lag)

    lag_stats[h_lag]["Kamper"] += 1
    lag_stats[h_lag]["xG_Totalt"] += m["xg_h"]
    lag_stats[h_lag]["xGA_Totalt"] += m["xg_a"]
    lag_stats[h_lag]["xG_AapentSpill"] += m["xg_op_h"]
    lag_stats[h_lag]["xGA_AapentSpill"] += m["xg_op_a"]
    lag_stats[h_lag]["xG_Dodball"] += m["xg_sp_h"]
    lag_stats[h_lag]["xGA_Dodball"] += m["xg_sp_a"]
    lag_stats[h_lag]["Store_Sjanser_For"] += m["bc_h"]
    lag_stats[h_lag]["Store_Sjanser_Imot"] += m["bc_a"]
    lag_stats[h_lag]["Pasningsprosent_Snitt"] += m["pass_h_pct"]
    lag_stats[h_lag]["Innlegg_For"] += m["cross_h"]
    lag_stats[h_lag]["Innlegg_Imot"] += m["cross_a"]
    lag_stats[h_lag]["Beroringer_IBoksen_For"] += m["box_h"]
    lag_stats[h_lag]["Beroringer_IBoksen_Imot"] += m["box_a"]

    lag_stats[a_lag]["Kamper"] += 1
    lag_stats[a_lag]["xG_Totalt"] += m["xg_a"]
    lag_stats[a_lag]["xGA_Totalt"] += m["xg_h"]
    lag_stats[a_lag]["xG_AapentSpill"] += m["xg_op_a"]
    lag_stats[a_lag]["xGA_AapentSpill"] += m["xg_op_h"]
    lag_stats[a_lag]["xG_Dodball"] += m["xg_sp_a"]
    lag_stats[a_lag]["xGA_Dodball"] += m["xg_sp_h"]
    lag_stats[a_lag]["Store_Sjanser_For"] += m["bc_a"]
    lag_stats[a_lag]["Store_Sjanser_Imot"] += m["bc_h"]
    lag_stats[a_lag]["Pasningsprosent_Snitt"] += m["pass_a_pct"]
    lag_stats[a_lag]["Innlegg_For"] += m["cross_a"]
    lag_stats[a_lag]["Innlegg_Imot"] += m["cross_h"]
    lag_stats[a_lag]["Beroringer_IBoksen_For"] += m["box_a"]
    lag_stats[a_lag]["Beroringer_IBoksen_Imot"] += m["box_h"]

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
    print("FEIL: Ingen kampdata i cache. Beholder eksisterende fotmob_taktikk.csv.")
    exit(1)

df = pd.DataFrame(rader).sort_values("Lag")
df.to_csv("fotmob_taktikk.csv", index=False)
print("Ferdig! Lagret fotmob_taktikk.csv med", len(df), "lag.")
