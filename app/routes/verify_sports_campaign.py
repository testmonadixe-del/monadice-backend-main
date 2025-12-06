from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from datetime import datetime
from app.core.deps import get_db
from app.models.verified_draft import VerifiedDraft
import requests
import json
import os

router = APIRouter(prefix="/verify-sports-campaign", tags=["Sports Verification"])

FOOTBALL_DATA_KEY = os.getenv("FOOTBALL_DATA_KEY")
API_BASE = "https://api.football-data.org/v4"

# ----------------------------------------------------
# LOAD LOCAL TEAMS.JSON
# ----------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
TEAMS_PATH = os.path.join(PROJECT_ROOT, "teams.json")

with open(TEAMS_PATH, "r") as f:
    TEAMS = json.load(f)


# ----------------------------------------------------
# API WRAPPER
# ----------------------------------------------------
def api_get(path: str):
    headers = {"X-Auth-Token": FOOTBALL_DATA_KEY}
    url = f"{API_BASE}{path}"

    print(f"⚽ API CALL: {url}")
    r = requests.get(url, headers=headers)
    print("📩 API RESPONSE:", r.text[:400], "...")

    if r.status_code != 200:
        raise HTTPException(500, f"Football-Data API error: {r.text}")

    return r.json()


# ----------------------------------------------------
# NORMALIZATION using teams.json
# ----------------------------------------------------
def normalize_team(name: str):
    """
    Normalize name like:
    "barca" → "FC Barcelona"
    "mancity" → "Manchester City"
    """
    name = name.lower().strip()

    for league, teams in TEAMS.items():
        for official in teams.keys():
            if name == official.lower():
                return official

            if name in official.lower():
                return official

    return None


def get_team_id(official_name: str):
    """Get ID from teams.json"""
    for league, teams in TEAMS.items():
        if official_name in teams:
            return teams[official_name]
    return None


# ----------------------------------------------------
# Resolve an unknown team via FootballData API search
# ----------------------------------------------------
def resolve_unknown_team(user_text: str):
    """Use FootballData search to find team ID."""
    query = user_text.replace(" ", "%20")
    res = api_get(f"/teams?name={query}")

    teams = res.get("teams", [])
    if not teams:
        return None, None

    # Take first result
    return teams[0]["name"], teams[0]["id"]


# ----------------------------------------------------
# Check for head-to-head match
# ----------------------------------------------------
def find_direct_match(team_id, opponent_id):
    """Check schedule of one team for a match against the other."""
    upcoming = api_get(f"/teams/{team_id}/matches?status=SCHEDULED")

    matches = upcoming.get("matches", [])
    print(f"🔥 TOTAL MATCHES FOUND FOR TEAM {team_id}: {len(matches)}")

    for m in matches:
        home = m["homeTeam"]["id"]
        away = m["awayTeam"]["id"]

        if (home == team_id and away == opponent_id) or (home == opponent_id and away == team_id):
            print("✅ DIRECT MATCH FOUND!")
            return m

    return None


# ----------------------------------------------------
# MAIN LOGIC
# ----------------------------------------------------
@router.post("/")
async def verify_sports_campaign(payload: dict, db: Session = Depends(get_db)):

    team_a_raw = payload.get("team_a", "")
    team_b_raw = payload.get("team_b", "")
    outcome = payload.get("outcome", "").lower()
    user_wallet = payload.get("user_wallet")

    if not team_a_raw or not team_b_raw or not user_wallet:
        raise HTTPException(400, "Missing fields team_a, team_b, or user_wallet.")

    if outcome not in ["beat", "draw", "lose"]:
        return {"verified": False, "message": "Outcome must be beat/draw/lose."}

    # Normalize both
    team_a_norm = normalize_team(team_a_raw)
    team_b_norm = normalize_team(team_b_raw)

    print("🔍 Normalized:", team_a_norm, team_b_norm)

    # CASE 4 — none recognized
    if not team_a_norm and not team_b_norm:
        return {
            "verified": False,
            "message": "Please choose popular teams from the 5 major European leagues."
        }

    # CASE 1 — both recognized
    if team_a_norm and team_b_norm:
        team_a_id = get_team_id(team_a_norm)
        team_b_id = get_team_id(team_b_norm)

        match = find_direct_match(team_a_id, team_b_id)
        if not match:
            # also check team_b schedule
            match = find_direct_match(team_b_id, team_a_id)

        if not match:
            return {"verified": False, "message": "No match found between the teams."}

        fixture = match

    # CASE 2 — only A recognized
    elif team_a_norm and not team_b_norm:
        team_a_id = get_team_id(team_a_norm)
        team_b_norm, team_b_id = resolve_unknown_team(team_b_raw)

        if not team_b_id:
            return {"verified": False, "message": "Team B could not be resolved."}

        match = find_direct_match(team_a_id, team_b_id)
        if not match:
            return {"verified": False, "message": "No match found between the teams."}

        fixture = match

    # CASE 3 — only B recognized
    else:
        team_b_id = get_team_id(team_b_norm)
        team_a_norm, team_a_id = resolve_unknown_team(team_a_raw)

        if not team_a_id:
            return {"verified": False, "message": "Team A could not be resolved."}

        match = find_direct_match(team_b_id, team_a_id)
        if not match:
            return {"verified": False, "message": "No match found between the teams."}

        fixture = match

    # ----------------------------------------------------
    # END TIME VALIDATION
    # ----------------------------------------------------
    user_end_time_raw = payload.get("end_time")  # may be None

    # Official kickoff
    kickoff_ts = int(datetime.fromisoformat(
        fixture["utcDate"].replace("Z", "+00:00")
    ).timestamp())

    adjusted_end_time = kickoff_ts  # always correct cutoff

    # If user provided end_time, check it
    if user_end_time_raw:
        try:
            user_end_ts = int(datetime.fromisoformat(
                user_end_time_raw.replace("Z", "+00:00")
            ).timestamp())
        except Exception:
            return {
                "verified": False,
                "message": "Invalid end_time format. Use ISO 8601 UTC like 2025-10-28T23:59:00Z."
            }

        # If user end_time is AFTER kickoff → return adjusted_end_time
        if user_end_ts > kickoff_ts:
            return {
                "verified": False,
                "message": "End time must be before kickoff. Here is the correct end_time.",
                "adjusted_end_time": kickoff_ts
            }
    # ----------------------------------------------------
    # Extract metadata
    # ----------------------------------------------------
    fixture_id = fixture["id"]
    match_time = fixture["utcDate"]
    league = fixture["competition"]["name"]
    country = fixture.get("competition", {}).get("area", {}).get("name", "Unknown")

    # ----------------------------------------------------
    # Save VerifiedDraft
    # ----------------------------------------------------
    existing = db.query(VerifiedDraft).filter_by(user_wallet=user_wallet).first()
    if existing:
        db.delete(existing)
        db.commit()

    parsed = {
        "verifiable": True,
        "team_a": team_a_norm,
        "team_b": team_b_norm,
        "team_a_id": team_a_id,
        "team_b_id": team_b_id,
        "outcome": outcome,
        "fixture_id": fixture_id,
        "match_time": match_time,
        "league": league,
        "country": country,
        "data_source": "football-data.org",
        "end_time": adjusted_end_time,
    }

    draft = VerifiedDraft(
        user_wallet=user_wallet,
        category="sports",
        data_source="football-data.org",
        symbol_or_entity=f"{team_a_norm} vs {team_b_norm}",
        operator=outcome,
        end_time=adjusted_end_time,
        raw_text=json.dumps(payload),
        parsed_data=parsed,
    )

    db.add(draft)
    db.commit()

    return {"verified": True, "parsed": parsed}