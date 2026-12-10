import time
import pandas as pd
from curl_cffi import requests

print("Henter Premier League 2026/27 terminliste og kamp-IDer fra FotMob...")

# Bruk curl_cffi med Chrome-imitasjon for å unngå blokkering
session = requests.Session(impersonate="chrome120")

# 1. Hent ligaoversikt for Premier League (id=47)
league_url = "https://www.fotmob.com/api/leagues?id=47"
res = session.get(league_url)
res.raise_for_status()
league_data = res.json()

all_matches = league_data.get("matches", {}).get("allMatches", [])
finished_matches = [m for m in all_matches if m.get("status", {}).get("finished") is True]

print(f"Fant {len(finished_matches)} ferdigspilte kamper. Henter kampdetaljer...")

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

# Hjelpefunksjon for å trekke ut en spesifikk statistikklinje fra FotMob matchDetails
def finn_stat(stats_grupper, nokkel):
    for gruppe in stats_grupper:
        for item in gruppe.get("stats", []):
            if item.get("key") == nokkel:
                vals = item.get("stats", [0, 0])
                return vals[0], vals[1]
    return 0, 0

# 2. Gå gjennom hver spilte kamp og hent taktiske tall
for idx, match in enumerate(finished_matches):
    match_id = match["id"]
    match_url = f"https://www.fotmob.com/api/matchDetails?matchId={match_id}"
    
    try:
        m_res = session.get(match_url)
        if m_res.status_code != 200:
            continue
        m_data = m_res.json()
        
        general = m_data.get("general", {})
        h_lag = general.get("homeTeam", {}).get("name")
        a_lag = general.get("awayTeam", {}).get("name")
        if not h_lag or not a_lag:
            continue
            
        init_lag(h_lag)
        init_lag(a_lag)
        
        stats_all = m_data.get("content", {}).get("stats", {}).get("Periods", {}).get("All", {}).get("stats", [])
        if not stats_all:
            continue

        # Trekk ut verdier [Hjemme, Borte]
        xg_h, xg_a = finn_stat(stats_all, "expected_goals")
        xg_op_h, xg_op_a = finn_stat(stats_all, "expected_goals_open_play")
        xg_sp_h, xg_sp_a = finn_stat(stats_all, "expected_goals_set_play")
        bc_h, bc_a = finn_stat(stats_all, "big_chance")
        pass_h, pass_a = finn_stat(stats_all, "accurate_passes")
        cross_h, cross_a = finn_stat(stats_all, "accurate_crosses")
        box_h, box_a = finn_stat(stats_all, "touches_opp_box")

        # Rens tallformater (f.eks. "450 (86%)" -> 86.0)
        def parse_pct(val):
            s = str(val)
            if "(" in s and "%" in s:
                return float(s.split("(")[1].replace("%)", ""))
            return 0.0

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

        # Liten pause for å være snill mot API-et
        time.sleep(0.25)

    except Exception as e:
        print(f"Hoppet over kamp {match_id}: {e}")

# 3. Beregn gjennomsnitt og lagre til CSV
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
