import pandas as pd
import soccerdata as sd

# ---------------------------------------------------------
# 1. UNDERSTAT: Åpent spill vs. Dødball & Press (2026/27)
# ---------------------------------------------------------
print("Henter Understat-data...")
understat = sd.Understat(leagues="ENG-Premier League", seasons="2026")

# Hent skudddata for å splitte OpenPlay vs. SetPiece/Corner
shots_df = understat.read_shot_events()

situasjoner_for = shots_df.pivot_table(
    index="team",
    columns="situation",
    values="xG",
    aggfunc="sum",
    fill_value=0
).round(2)

# Hent lagkampstatistikk for PPDA og innsluppet xG
team_match_df = understat.read_team_match_stats()
lag_oppsummering = team_match_df.groupby("team").agg(
    Kamper=("xG", "count"),
    xG_Totalt=("xG", "sum"),
    xGA_Totalt=("xGA", "sum"),
    PPDA_Snitt=("ppda", "mean"),
    OPPDA_Snitt=("oppda", "mean"),
    Deep_Completions_For=("deep", "sum"),
    Deep_Completions_Imot=("deep_allowed", "sum")
).round(2)

understat_samlet = lag_oppsummering.join(situasjoner_for)
understat_samlet.to_csv("understat_situasjoner.csv")
print("Lagret understat_situasjoner.csv")

# ---------------------------------------------------------
# 2. FBREF: Sjanseskaping (SCA) & Frispilling bakfra (2026/27)
# ---------------------------------------------------------
print("Henter FBref-data...")
fbref = sd.FBref(leagues="ENG-Premier League", seasons="2026")

gca_for = fbref.read_team_season_stats(stat_type="goal_shot_creation")
gca_imot = fbref.read_team_season_stats(stat_type="goal_shot_creation", opponent_stats=True)
passing_for = fbref.read_team_season_stats(stat_type="passing")
possession_for = fbref.read_team_season_stats(stat_type="possession")

def flat_kolonner(df, prefiks=""):
    df.columns = [
        f"{prefiks}{'_'.join(filter(None, map(str, col))).strip()}"
        if isinstance(col, tuple) else f"{prefiks}{col}"
        for col in df.columns.values
    ]
    return df

gca_for = flat_kolonner(gca_for, "SCA_For_")
gca_imot = flat_kolonner(gca_imot, "SCA_Imot_")
passing_for = flat_kolonner(passing_for, "Pass_")
possession_for = flat_kolonner(possession_for, "Poss_")

fbref_samlet = gca_for.join(gca_imot).join(passing_for).join(possession_for)
fbref_samlet.to_csv("fbref_spillestil.csv")
print("Lagret fbref_spillestil.csv")
