from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import math
import unicodedata
import time

import pandas as pd
import requests
import streamlit as st

OPTICODDS_API_BASE_URL = "https://api.opticodds.com/api/v3"
NHL_API_BASE_URL = "https://api-web.nhle.com/v1"
PACIFIC_TIME = ZoneInfo("America/Los_Angeles")

TARGET_BOOKS = {"draftkings", "fanduel", "bet365"}
BOOK_LABELS = {
    "draftkings": "DraftKings",
    "fanduel": "FanDuel",
    "bet365": "Bet365",
}

TEAM_CODES = {
    "Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF",
    "Calgary Flames": "CGY", "Carolina Hurricanes": "CAR", "Chicago Blackhawks": "CHI",
    "Colorado Avalanche": "COL", "Columbus Blue Jackets": "CBJ", "Dallas Stars": "DAL",
    "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
    "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montreal Canadiens": "MTL",
    "Montréal Canadiens": "MTL", "Nashville Predators": "NSH", "New Jersey Devils": "NJD",
    "New York Islanders": "NYI", "New York Rangers": "NYR", "Ottawa Senators": "OTT",
    "Philadelphia Flyers": "PHI", "Pittsburgh Penguins": "PIT", "San Jose Sharks": "SJS",
    "Seattle Kraken": "SEA", "St Louis Blues": "STL", "St. Louis Blues": "STL", "Tampa Bay Lightning": "TBL",
    "Toronto Maple Leafs": "TOR", "Utah Mammoth": "UTA", "Utah Hockey Club": "UTA",
    "Vancouver Canucks": "VAN", "Vegas Golden Knights": "VGK",
    "Washington Capitals": "WSH", "Winnipeg Jets": "WPG",
}

PLAYER_NAME_ALIASES = {
    "joseph veleno": "joe veleno",
    "zachary bolduc": "zack bolduc",
    "christopher tanev": "chris tanev",
    "elias pettersson 2004": "elias pettersson",
    "egor chinakhov": "yegor chinakhov",
    "dmitry simashev": "dmitri simashev",
    "charles-alexis legault": "charles alexis legault",
    "charlesalexis legault": "charles alexis legault",
    "alex wennberg": "alexander wennberg",
    "nicholas robertson": "nick robertson",
    "stanley hoyt": "hoyt stanley",
    "tim stuetzle": "tim stutzle",
    "yurov danila": "danila yurov",
    "maxim v shabanov": "maxim shabanov",
    "severson damon": "damon severson",
    "boko imama": "bokondji imama",
    "grundstrom carl": "carl grundstrom",
    "carl grundström": "carl grundstrom",
    "gabriel perreault": "gabe perreault",
    "toninato dominic": "dominic toninato",
    "alexander kerfoot": "alex kerfoot",
    "vitali pinchuk": "vitaly pinchuk",
    "nick paul": "nicholas paul",
    "josh samanski": "joshua samanski",
    "jonathan brodzinski": "jonny brodzinski",
    "jaroslav chmelař": "jaroslav chmelar",
    "artyom duda": "artem duda",
    "elias nils pettersson": "elias pettersson",
    "elias pettersson c": "elias pettersson",
    "sammy blais": "sam blais",
    "cameron york": "cam york",
}
PLAYER_TEAM_OVERRIDES = {
    "hoyt stanley": "Ottawa Senators",
    "severson damon": "Columbus Blue Jackets",
    "damon severson": "Columbus Blue Jackets",
    "boko imama": "Florida Panthers",
    "carl grundstrom": "Philadelphia Flyers",
    "grundstrom carl": "Philadelphia Flyers",
    "dominic toninato": "Chicago Blackhawks",
    "alex kerfoot": "Nashville Predators",
    "alexander kerfoot": "Nashville Predators",
    "vitaly pinchuk": "Nashville Predators",
    "vitali pinchuk": "Nashville Predators",
    "nicholas paul": "Toronto Maple Leafs",
    "jared wright": "Los Angeles Kings",
    "jorian donovan": "Ottawa Senators",
    "joshua samanski": "Edmonton Oilers",
    "roger mcqueen": "Anaheim Ducks",
    "jonny brodzinski": "Washington Capitals",
    "jaroslav chmelar": "New York Rangers",
    "taylor makar": "Colorado Avalanche",
    "artem duda": "Utah Mammoth",
    "trey taylor": "Dallas Stars",
    "dylan hryckowian": "Dallas Stars",
    "martin chromiak": "Los Angeles Kings",
    "elias pettersson": "Vancouver Canucks",
    "filip bystedt": "San Jose Sharks",
    "philip tomasino": "Ottawa Senators",
    "sam blais": "Ottawa Senators",
    "zac jones": "Vancouver Canucks",
    "ben mccartney": "Vancouver Canucks",
    "brett berard": "Montreal Canadiens",
    "cameron lund": "San Jose Sharks",
    "anton silayev": "New Jersey Devils",
    "jani nyman": "Seattle Kraken",
    "jagger firkus": "Seattle Kraken",
    "dominic james": "Tampa Bay Lightning",
    "cameron berg": "New York Islanders",
    "justin holl": "Washington Capitals",
    "gregor biber": "Utah Mammoth",
}

MANUAL_DK_ANYTIME_FALLBACKS = {
    "cam york": {
        "player": "Cam York",
        "team": "Philadelphia Flyers",
        "odds": 1300,
    },
}

def american_to_implied_probability(odds: int) -> float:
    if odds > 0:
        return 100 / (odds + 100) * 100
    return abs(odds) / (abs(odds) + 100) * 100


def format_american_odds(odds) -> str:
    if pd.isna(odds):
        return "—"
    return f"{int(odds):+d}"


def normalize_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    normalized = "".join(
        character for character in normalized.lower()
        if character.isalnum() or character.isspace()
    )
    normalized = " ".join(normalized.split())
    return PLAYER_NAME_ALIASES.get(normalized, normalized)


def event_start_time(event: dict) -> datetime:
    game_time = datetime.fromisoformat(event["commence_time"].replace("Z", "+00:00"))
    return game_time.astimezone(PACIFIC_TIME)


def event_is_on_date(event: dict, date) -> bool:
    return event_start_time(event).date() == date


def event_is_pregame(event: dict) -> bool:
    return event_start_time(event) > datetime.now(PACIFIC_TIME)


def sign_color(value):
    if pd.isna(value):
        return ""
    if value > 0:
        return "color: #16c784; font-weight: 700;"
    if value < 0:
        return "color: #ff4b4b; font-weight: 700;"
    return ""

def replacement_highlight(value):
    if pd.notna(value) and value != "—":
        return "background-color: #FFF3CD; color: #92400E; font-weight: 700;"
    return ""

def sportsbook_header_color(headers):
    colors = {
        "DK Odds": "color: #7CFC00; font-weight: 500;",
        "DK Implied %": "color: #7CFC00; font-weight: 500;",
        "DK xG": "color: #7CFC00; font-weight: 500;",

        "FD Odds": "color: #60A5FA; font-weight: 500;",
        "FD Difference": "color: #60A5FA; font-weight: 500;",
        "FD Implied %": "color: #60A5FA; font-weight: 500;",
        "FD xG": "color: #60A5FA; font-weight: 500;",
        "FD xG Diff": "color: #60A5FA; font-weight: 500;",

        "Bet365 Odds": "color: #22C55E; font-weight: 500;",
        "Bet365 Difference": "color: #22C55E; font-weight: 500;",
        "Bet365 Implied %": "color: #22C55E; font-weight: 500;",
        "Bet365 xG": "color: #22C55E; font-weight: 500;",
        "Bet365 xG Diff": "color: #22C55E; font-weight: 500;",
    }
    return [colors.get(header, "") for header in headers]

@st.cache_data(ttl=60, show_spinner=False)
def get_nhl_events(api_key: str):
    response = requests.get(
        f"{OPTICODDS_API_BASE_URL}/fixtures/active",
        headers={"X-Api-Key": api_key},
        params={"league": "nhl"},
        timeout=20,
    )
    response.raise_for_status()
    events = []
    for fixture in response.json().get("data", []):
        home_teams = fixture.get("home_competitors", [])
        away_teams = fixture.get("away_competitors", [])
        if not home_teams or not away_teams:
            continue
        events.append(
            {
                "id": fixture["id"],
                "commence_time": fixture["start_date"],
                "home_team": home_teams[0]["name"],
                "away_team": away_teams[0]["name"],
            }
        )
    return events


def find_opticodds_rows(value):
    rows = []
    if isinstance(value, dict):
        if "sportsbook" in value and "price" in value and "market" in value:
            rows.append(value)
        for child in value.values():
            rows.extend(find_opticodds_rows(child))
    elif isinstance(value, list):
        for child in value:
            rows.extend(find_opticodds_rows(child))
    return rows


def find_opticodds_fixture(value):
    if isinstance(value, dict):
        if "home_competitors" in value and "away_competitors" in value:
            return value
        for child in value.values():
            fixture = find_opticodds_fixture(child)
            if fixture is not None:
                return fixture
    elif isinstance(value, list):
        for child in value:
            fixture = find_opticodds_fixture(child)
            if fixture is not None:
                return fixture
    return None

@st.cache_data(ttl=60, show_spinner=False)
def get_active_bet365_markets(api_key: str, event_id: str):
    response = requests.get(
        f"{OPTICODDS_API_BASE_URL}/markets/active",
        headers={"X-Api-Key": api_key},
        params={
            "fixture_id": event_id,
            "sportsbook": "bet365",
        },
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=60, show_spinner=False)
def get_anytime_goal_odds(api_key: str, event_id: str):
    params = [
        ("fixture_id", event_id),
        ("sportsbook", "draftkings"),
        ("sportsbook", "fanduel"),
        ("sportsbook", "bet365"),
        ("market", "Anytime Goal Scorer"),
        ("market", "Team Total"),
        ("market", "Total Goals"),
        ("market", "puck_line"),
        ("market", "moneyline"),
        ("odds_format", "AMERICAN"),
    ]
    response = requests.get(
        f"{OPTICODDS_API_BASE_URL}/fixtures/odds",
        headers={"X-Api-Key": api_key},
        params=params,
        timeout=20,
    )
    response.raise_for_status()
    response_json = response.json()
    fixture = find_opticodds_fixture(response_json.get("data", response_json))
    if fixture is None:
        raise requests.exceptions.RequestException("Fixture details were not returned by OpticOdds.")
    home_teams = fixture.get("home_competitors", [])
    away_teams = fixture.get("away_competitors", [])
    return {
        "home_team": home_teams[0]["name"],
        "away_team": away_teams[0]["name"],
        "odds": find_opticodds_rows(response_json.get("data", response_json)),
    }, response.headers


@st.cache_data(ttl=21600, show_spinner=False)
def get_team_roster(team_code: str):
    url = f"{NHL_API_BASE_URL}/roster/{team_code}/current"

    for attempt in range(4):
        response = requests.get(url, timeout=20)

        if response.status_code != 429:
            response.raise_for_status()
            break

        if attempt == 3:
            response.raise_for_status()

        try:
            wait_seconds = float(response.headers.get("Retry-After", 2 ** (attempt + 1)))
        except ValueError:
            wait_seconds = 2 ** (attempt + 1)

        time.sleep(min(wait_seconds, 20))

    players = []
    for group in ["forwards", "defensemen", "goalies"]:
        for player in response.json().get(group, []):
            first_name = player.get("firstName", {}).get("default", "")
            last_name = player.get("lastName", {}).get("default", "")
            full_name = f"{first_name} {last_name}".strip()

            if full_name:
                players.append(normalize_name(full_name))

    return players


def build_player_team_map(home_team: str, away_team: str):
    team_map = {}
    for player in get_team_roster(TEAM_CODES[home_team]):
        team_map[player] = home_team
    for player in get_team_roster(TEAM_CODES[away_team]):
        team_map[player] = away_team
    return team_map


def normalize_odds(odds_payload: dict, player_team_map: dict) -> pd.DataFrame:
    rows = []
    goal_rows = [
        odd for odd in odds_payload.get("odds", [])
        if odd.get("market") == "Anytime Goal Scorer"
    ]
    for book_key in TARGET_BOOKS:
        book_odds = [odd for odd in goal_rows if odd.get("sportsbook", "").lower() == book_key]
        if book_key not in TARGET_BOOKS:
            continue
        pettersson_odds = [
            odd for odd in book_odds
            if normalize_name(odd.get("name") or odd.get("selection") or "") == "elias pettersson"
        ]
        pettersson_rank = {
            id(odd): rank
            for rank, odd in enumerate(
                sorted(
                    pettersson_odds,
                    key=lambda item: american_to_implied_probability(item["price"]),
                    reverse=True,
                )
            )
        }
        for odd in book_odds:
            if odd.get("price") is None:
                continue
            raw_player_name = odd.get("name") or odd.get("selection") or "Unknown player"
            player_name = raw_player_name
            if normalize_name(raw_player_name) == "elias pettersson" and len(pettersson_odds) > 1:
                player_name = "Elias Pettersson (F)" if pettersson_rank[id(odd)] == 0 else "Elias Pettersson (D)"
            odds = odd["price"]
            rows.append(
                {
                    "Player": player_name,
                    "Team": PLAYER_TEAM_OVERRIDES.get(
                    normalize_name(raw_player_name),
                    player_team_map.get(normalize_name(raw_player_name), "Unmatched"),
                    ),
                    "Book Key": book_key,
                    "American Odds": odds,
                    "Implied Probability": american_to_implied_probability(odds),
                }
            )
    return pd.DataFrame(rows)

def add_manual_dk_fallbacks(raw_odds: pd.DataFrame) -> pd.DataFrame:
    if raw_odds is None or raw_odds.empty:
        return raw_odds

    existing_player_keys = set(raw_odds["Player"].map(normalize_name))
    existing_dk_keys = set(
        raw_odds.loc[
            raw_odds["Book Key"] == "draftkings",
            "Player",
        ].map(normalize_name)
    )

    manual_rows = []

    for player_key, fallback in MANUAL_DK_ANYTIME_FALLBACKS.items():
        if player_key not in existing_player_keys:
            continue

        if player_key in existing_dk_keys:
            continue

        manual_rows.append(
            {
                "Player": fallback["player"],
                "Team": fallback["team"],
                "Book Key": "draftkings",
                "American Odds": fallback["odds"],
                "Implied Probability": american_to_implied_probability(
                    fallback["odds"]
                ),
                "Odds Source": "Manual fallback",
            }
        )

    if not manual_rows:
        return raw_odds

    return pd.concat(
        [raw_odds, pd.DataFrame(manual_rows)],
        ignore_index=True,
    )


def outcome_team(outcome: dict, home_team: str, away_team: str):
    description = outcome.get("description", "")
    normalized_description = normalize_name(description)
    for team in [home_team, away_team]:
        normalized_team = normalize_name(team)
        if normalized_description == normalized_team or normalized_team in normalized_description:
            return team
    return None


def extract_team_totals(odds_payload: dict, home_team: str, away_team: str) -> pd.DataFrame:
    rows = []

    for odd in odds_payload.get("odds", []):
        book_key = odd.get("sportsbook", "").lower()
        if book_key not in TARGET_BOOKS or odd.get("market") != "Team Total":
            continue

        side = str(odd.get("selection_line", "")).title()
        price = odd.get("price")
        point = odd.get("points")
        text = f"{odd.get('name', '')} {odd.get('selection', '')}"
        team = next(
            (
                candidate for candidate in [home_team, away_team]
                if normalize_name(candidate) in normalize_name(text)
            ),
            None,
        )

        if side not in {"Over", "Under"} or price is None or point is None or team is None:
            continue

        rows.append(
            {
                "Team": team,
                "Book Key": book_key,
                "Market Key": "team_totals" if odd.get("is_main") else "alternate_team_totals",
                "Side": side,
                "Line": float(point),
                "American Odds": price,
                "Raw Probability": american_to_implied_probability(price) / 100,
            }
        )

    return pd.DataFrame(rows)


def poisson_probability_at_least(goal_rate: float, goals: int) -> float:
    probability = math.exp(-goal_rate)
    cumulative_probability = probability
    for goal in range(1, goals):
        probability *= goal_rate / goal
        cumulative_probability += probability
    return 1 - cumulative_probability


def implied_goals_from_team_total(line: float, fair_over_probability: float):
    # Half-goal lines avoid a push and can be directly inverted into a Poisson rate.
    if abs(line - round(line)) < 0.001:
        return float("nan")
    threshold = math.floor(line) + 1
    low, high = 0.0, 10.0
    for _ in range(80):
        midpoint = (low + high) / 2
        if poisson_probability_at_least(midpoint, threshold) < fair_over_probability:
            low = midpoint
        else:
            high = midpoint
    return (low + high) / 2


def interpolate_missing_side_probability(
    market_rows: pd.DataFrame,
    target_line: float,
    missing_side: str,
) -> float:
    """Estimate a missing Over/Under probability from adjacent offered lines."""
    side_rows = (
        market_rows.loc[
            market_rows["Side"] == missing_side,
            ["Line", "Raw Probability"],
        ]
        .drop_duplicates(subset=["Line"])
        .sort_values("Line")
    )

    lower = side_rows.loc[side_rows["Line"] < target_line].tail(1)
    upper = side_rows.loc[side_rows["Line"] > target_line].head(1)

    # Do not extrapolate: only fill a gap with a line on each side.
    if lower.empty or upper.empty:
        return float("nan")

    lower_line = float(lower["Line"].iloc[0])
    lower_probability = float(lower["Raw Probability"].iloc[0])
    upper_line = float(upper["Line"].iloc[0])
    upper_probability = float(upper["Raw Probability"].iloc[0])

    weight = (target_line - lower_line) / (upper_line - lower_line)

    return lower_probability + weight * (
        upper_probability - lower_probability
    )


def build_team_total_implied_goals(team_totals: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "Team",
        "Book Key",
        "Team Total",
        "Fair Over %",
        "Market Implied Goals",
    ]

    if team_totals.empty:
        return pd.DataFrame(columns=columns)

    rows = []

    # Keep each sportsbook and market separate while completing missing sides.
    for (team, book_key, market_key), market_rows in team_totals.groupby(
        ["Team", "Book Key", "Market Key"]
    ):
        for line, line_rows in market_rows.groupby("Line"):
            over = line_rows.loc[
                line_rows["Side"] == "Over", "Raw Probability"
            ]
            under = line_rows.loc[
                line_rows["Side"] == "Under", "Raw Probability"
            ]

            over_probability = (
                float(over.iloc[0]) if not over.empty else float("nan")
            )
            under_probability = (
                float(under.iloc[0]) if not under.empty else float("nan")
            )

            # If one side is missing, estimate it from the nearest same-side
            # total below and above this line.
            if pd.isna(over_probability):
                over_probability = interpolate_missing_side_probability(
                    market_rows,
                    float(line),
                    "Over",
                )

            if pd.isna(under_probability):
                under_probability = interpolate_missing_side_probability(
                    market_rows,
                    float(line),
                    "Under",
                )

            # Skip a line if it still cannot be completed safely.
            if pd.isna(over_probability) or pd.isna(under_probability):
                continue

            fair_over_probability = over_probability / (
                over_probability + under_probability
            )

            rows.append(
                {
                    "Team": team,
                    "Book Key": book_key,
                    "Market Key": market_key,
                    "Team Total": float(line),
                    "Fair Over %": fair_over_probability * 100,
                    "Market Implied Goals": implied_goals_from_team_total(
                        float(line),
                        fair_over_probability,
                    ),
                }
            )

    if not rows:
        return pd.DataFrame(columns=columns)

    rates = pd.DataFrame(rows)

    # OpticOdds marks the sportsbook's balanced line as the main team total.
    rates["source_priority"] = rates["Market Key"].ne(
        "team_totals"
    ).astype(int)

    rates["balance_distance"] = (
        rates["Fair Over %"] / 100 - 0.5
    ).abs()

    rates = (
        rates.sort_values(
            ["Team", "Book Key", "source_priority", "balance_distance"]
        )
        .drop_duplicates(["Team", "Book Key"], keep="first")
        .reset_index(drop=True)
    )
    return rates[columns]

def poisson_goal_distribution(goal_rate: float, max_goals: int = 20) -> list[float]:
    return [
        math.exp(-goal_rate) * (goal_rate ** goals) / math.factorial(goals)
        for goals in range(max_goals + 1)
    ]


def solve_home_goal_rate(
    total_goal_rate: float,
    target_probability: float,
    probability_function,
) -> float:
    """Find the home-team goal rate that matches a market probability."""
    low = 0.01
    high = max(total_goal_rate - 0.01, 0.02)

    for _ in range(80):
        home_rate = (low + high) / 2
        probability = probability_function(home_rate)

        if probability < target_probability:
            low = home_rate
        else:
            high = home_rate

    return (low + high) / 2


def home_moneyline_probability(total_goal_rate: float, home_goal_rate: float) -> float:
    """Poisson estimate of home win probability; ties are split evenly."""
    away_goal_rate = max(total_goal_rate - home_goal_rate, 0.01)
    home_probabilities = poisson_goal_distribution(home_goal_rate)
    away_probabilities = poisson_goal_distribution(away_goal_rate)

    probability = 0.0
    for home_goals, home_probability in enumerate(home_probabilities):
        for away_goals, away_probability in enumerate(away_probabilities):
            if home_goals > away_goals:
                probability += home_probability * away_probability
            elif home_goals == away_goals:
                probability += 0.5 * home_probability * away_probability

    return probability


def home_puck_line_cover_probability(
    total_goal_rate: float,
    home_goal_rate: float,
    home_puck_line: float,
) -> float:
    """Poisson estimate of the home team covering its puck line."""
    away_goal_rate = max(total_goal_rate - home_goal_rate, 0.01)
    home_probabilities = poisson_goal_distribution(home_goal_rate)
    away_probabilities = poisson_goal_distribution(away_goal_rate)

    probability = 0.0
    for home_goals, home_probability in enumerate(home_probabilities):
        for away_goals, away_probability in enumerate(away_probabilities):
            if home_goals + home_puck_line > away_goals:
                probability += home_probability * away_probability

    return probability


def no_vig_probability(first_price: int, second_price: int) -> float:
    first_probability = american_to_implied_probability(first_price) / 100
    second_probability = american_to_implied_probability(second_price) / 100
    return first_probability / (first_probability + second_probability)


def build_bet365_derived_team_rates(
    odds_payload: dict,
    home_team: str,
    away_team: str,
) -> pd.DataFrame:
    """
    Creates Bet365 Team xG from:
    1. Total Goals for game-goal environment
    2. Moneyline for team strength
    3. Puck Line as a secondary team-split signal
    """
    columns = [
        "Team",
        "Book Key",
        "Team Total",
        "Fair Over %",
        "Market Implied Goals",
    ]

    bet365_odds = [
        odd
        for odd in odds_payload.get("odds", [])
        if str(odd.get("sportsbook", "")).lower() == "bet365"
    ]

    # Use balanced half-goal total lines to infer the expected game total.
    total_rows = [
        odd
        for odd in bet365_odds
        if str(odd.get("market_id", "")).lower() == "total_goals"
        and odd.get("price") is not None
        and odd.get("points") is not None
    ]

    total_candidates = []

    for line in sorted({float(odd["points"]) for odd in total_rows}):
        # Integer totals can push. Use 5.5 / 6.5-style lines instead.
        if abs(line - round(line)) < 0.001:
            continue

        line_rows = [
            odd for odd in total_rows if float(odd["points"]) == line
        ]

        over = next(
            (
                odd for odd in line_rows
                if str(odd.get("selection_line", "")).lower() == "over"
            ),
            None,
        )
        under = next(
            (
                odd for odd in line_rows
                if str(odd.get("selection_line", "")).lower() == "under"
            ),
            None,
        )

        if over is None or under is None:
            continue

        fair_over_probability = no_vig_probability(
            over["price"],
            under["price"],
        )

        implied_total_goals = implied_goals_from_team_total(
            line,
            fair_over_probability,
        )

        if pd.notna(implied_total_goals):
            total_candidates.append(
                {
                    "goal_rate": implied_total_goals,
                    "fair_over_probability": fair_over_probability,
                }
            )

    if not total_candidates:
        return pd.DataFrame(columns=columns)

    # Select the offered half-goal total closest to a 50/50 market.
    total_choice = min(
        total_candidates,
        key=lambda item: abs(item["fair_over_probability"] - 0.5),
    )
    total_goal_rate = total_choice["goal_rate"]

    main_moneyline_rows = [
        odd
        for odd in bet365_odds
        if str(odd.get("market_id", "")).lower() == "moneyline"
        and odd.get("is_main") is True
        and odd.get("price") is not None
    ]

    home_moneyline = next(
        (
            odd for odd in main_moneyline_rows
            if normalize_name(odd.get("selection", "")) == normalize_name(home_team)
        ),
        None,
    )
    away_moneyline = next(
        (
            odd for odd in main_moneyline_rows
            if normalize_name(odd.get("selection", "")) == normalize_name(away_team)
        ),
        None,
    )

    home_rate_from_moneyline = None
    if home_moneyline is not None and away_moneyline is not None:
        fair_home_win_probability = no_vig_probability(
            home_moneyline["price"],
            away_moneyline["price"],
        )
        home_rate_from_moneyline = solve_home_goal_rate(
            total_goal_rate,
            fair_home_win_probability,
            lambda home_rate: home_moneyline_probability(
                total_goal_rate,
                home_rate,
            ),
        )

    main_puck_rows = [
        odd
        for odd in bet365_odds
        if str(odd.get("market_id", "")).lower() == "puck_line"
        and odd.get("is_main") is True
        and odd.get("price") is not None
        and odd.get("points") is not None
    ]

    home_puck_line = next(
        (
            odd for odd in main_puck_rows
            if normalize_name(odd.get("selection", "")) == normalize_name(home_team)
        ),
        None,
    )
    away_puck_line = next(
        (
            odd for odd in main_puck_rows
            if normalize_name(odd.get("selection", "")) == normalize_name(away_team)
        ),
        None,
    )

    home_rate_from_puck_line = None
    if home_puck_line is not None and away_puck_line is not None:
        fair_home_cover_probability = no_vig_probability(
            home_puck_line["price"],
            away_puck_line["price"],
        )
        home_rate_from_puck_line = solve_home_goal_rate(
            total_goal_rate,
            fair_home_cover_probability,
            lambda home_rate: home_puck_line_cover_probability(
                total_goal_rate,
                home_rate,
                float(home_puck_line["points"]),
            ),
        )

    # Moneyline is the primary split; puck line provides a secondary check.
    if home_rate_from_moneyline is not None and home_rate_from_puck_line is not None:
        home_goal_rate = (
            0.60 * home_rate_from_moneyline
            + 0.40 * home_rate_from_puck_line
        )
    elif home_rate_from_moneyline is not None:
        home_goal_rate = home_rate_from_moneyline
    elif home_rate_from_puck_line is not None:
        home_goal_rate = home_rate_from_puck_line
    else:
        return pd.DataFrame(columns=columns)

    home_goal_rate = min(
        max(home_goal_rate, 0.01),
        total_goal_rate - 0.01,
    )
    away_goal_rate = total_goal_rate - home_goal_rate

    return pd.DataFrame(
        [
            {
                "Team": home_team,
                "Book Key": "bet365",
                "Team Total": home_goal_rate,
                "Fair Over %": float("nan"),
                "Market Implied Goals": home_goal_rate,
            },
            {
                "Team": away_team,
                "Book Key": "bet365",
                "Team Total": away_goal_rate,
                "Fair Over %": float("nan"),
                "Market Implied Goals": away_goal_rate,
            },
        ]
    )

def add_player_implied_goals(raw_odds: pd.DataFrame, team_goal_rates: pd.DataFrame) -> pd.DataFrame:
    odds = raw_odds.copy()
    probabilities = (odds["Implied Probability"] / 100).clip(upper=0.999999)
    odds["Scorer Derived xG"] = probabilities.map(
        lambda probability: -math.log1p(-probability)
    )

    scorer_totals = (
        odds.loc[odds["Team"] != "Unmatched"]
        .groupby(["Team", "Book Key"])["Scorer Derived xG"]
        .sum()
        .to_dict()
    )
    market_rates = (
        team_goal_rates.set_index(["Team", "Book Key"])["Market Implied Goals"].to_dict()
        if not team_goal_rates.empty
        else {}
    )

    def calibrated_xg(row):
        key = (row["Team"], row["Book Key"])
        scorer_total = scorer_totals.get(key)
        market_rate = market_rates.get(key)
        if scorer_total is None or pd.isna(market_rate) or scorer_total <= 0:
            return row["Scorer Derived xG"]
        return row["Scorer Derived xG"] / scorer_total * market_rate

    odds["Player Implied Goals"] = odds.apply(calibrated_xg, axis=1)
    return odds


def build_player_comparison(raw_odds: pd.DataFrame) -> pd.DataFrame:
    pivot = raw_odds.pivot_table(
        index="Player",
        columns="Book Key",
        values=["American Odds", "Implied Probability", "Player Implied Goals"],
        aggfunc="first",
    )

    def get_column(metric: str, book: str):
        if (metric, book) in pivot.columns:
            return pivot[(metric, book)]
        return pd.Series(index=pivot.index, dtype="float64")

    comparison = pd.DataFrame(
        {
            "Player": pivot.index,
            "DK Odds": get_column("American Odds", "draftkings"),
            "FD Odds": get_column("American Odds", "fanduel"),
            "Bet365 Odds": get_column("American Odds", "bet365"),
            "DK Implied %": get_column("Implied Probability", "draftkings"),
            "FD Implied %": get_column("Implied Probability", "fanduel"),
            "Bet365 Implied %": get_column("Implied Probability", "bet365"),
            "DK xG": get_column("Player Implied Goals", "draftkings"),
            "FD xG": get_column("Player Implied Goals", "fanduel"),
            "Bet365 xG": get_column("Player Implied Goals", "bet365"),
        }
    ).reset_index(drop=True)
    comparison["FD Difference"] = comparison["FD Implied %"] - comparison["DK Implied %"]
    comparison["FD xG Diff"] = comparison["FD xG"] - comparison["DK xG"]
    comparison["Bet365 Difference"] = (
            comparison["Bet365 Implied %"] - comparison["DK Implied %"]
    )

    comparison["Bet365 xG Diff"] = (
            comparison["Bet365 xG"] - comparison["DK xG"]
    )

    comparison["Best Price"] = comparison[
        ["DK Odds", "FD Odds", "Bet365 Odds"]
    ].max(axis=1)

    def best_book(row):
        prices = []
        if pd.notna(row["DK Implied %"]):
            prices.append(("DraftKings", row["DK Implied %"]))
        if pd.notna(row["FD Implied %"]):
            prices.append(("FanDuel", row["FD Implied %"]))
        if pd.notna(row["Bet365 Implied %"]):
            prices.append(("Bet365", row["Bet365 Implied %"]))
        return min(prices, key=lambda item: item[1])[0] if prices else "—"

    comparison["Best Price"] = comparison.apply(best_book, axis=1)
    comparison["Best Implied %"] = comparison[["DK Implied %", "FD Implied %", "Bet365 Implied %"]].min(axis=1)
    comparison = comparison.sort_values(["Best Implied %", "Player"], ascending=[False, True])
    comparison["DK Odds"] = comparison["DK Odds"].apply(format_american_odds)
    comparison["FD Odds"] = comparison["FD Odds"].apply(format_american_odds)
    comparison["Bet365 Odds"] = comparison["Bet365 Odds"].apply(format_american_odds)
    return comparison[
        [
            "Player",
            "DK Odds",
            "FD Odds",
            "Bet365 Odds",
            "FD Difference",
            "Bet365 Difference",
            "DK Implied %",
            "FD Implied %",
            "Bet365 Implied %",
            "DK xG",
            "FD xG",
            "Bet365 xG",
            "FD xG Diff",
            "Bet365 xG Diff",
            "Best Price",
        ]
    ]


def build_team_summary(raw_odds: pd.DataFrame, team_goal_rates: pd.DataFrame, home_team: str, away_team: str):
    rate_lookup = (
        team_goal_rates.set_index(["Team", "Book Key"]).to_dict("index")
        if not team_goal_rates.empty
        else {}
    )
    summary_rows = []
    for team, side in [(home_team, "H"), (away_team, "A")]:
        row = {"Team": f"{team} ({side})"}
        for book_key, prefix in [("draftkings", "DK"), ("fanduel", "FD"), ("bet365", "Bet365")]:
            book_odds = raw_odds.loc[(raw_odds["Team"] == team) & (raw_odds["Book Key"] == book_key)]
            rate_data = rate_lookup.get((team, book_key), {})
            team_xg = rate_data.get("Market Implied Goals", float("nan"))
            scorer_xg = book_odds["Scorer Derived xG"].sum() if not book_odds.empty else float("nan")
            row[f"{prefix} Players"] = book_odds["Player"].nunique()
            row[f"{prefix} Team xG"] = team_xg
            row[f"{prefix} Scorer xG"] = scorer_xg
            row[f"{prefix} Gap"] = scorer_xg - team_xg if pd.notna(team_xg) else float("nan")
        summary_rows.append(row)
    return pd.DataFrame(summary_rows)


def display_player_section(team_name: str, side: str, team_odds: pd.DataFrame):
    st.markdown(f"#### {team_name} ({side})")
    if team_odds.empty:
        st.info("No matched anytime-goal prices were returned for this team.")
        return
    comparison = build_player_comparison(team_odds)
    styled_comparison = (
        comparison.style
        .apply_index(sportsbook_header_color, axis=1)
        .map(sign_color, subset=[
            "FD Difference",
            "Bet365 Difference",
            "FD xG Diff",
            "Bet365 xG Diff",
        ])

        .format(
            {
                "DK Implied %": "{:.2f}%",
                "FD Implied %": "{:.2f}%",
                "Bet365 Implied %": "{:.2f}%",
                "FD Difference": "{:+.2f}%",
                "Bet365 Difference": "{:+.2f}%",
                "DK xG": "{:.3f}",
                "FD xG": "{:.3f}",
                "Bet365 xG": "{:.3f}",
                "FD xG Diff": "{:+.3f}",
                "Bet 365 xG Diff": "{:+.3f}",
            }
        )
    )

    st.markdown(
        f"""
        <div style="overflow-x: auto;">
            {styled_comparison.to_html()}
        </div>
        """,
        unsafe_allow_html=True,
    )


st.set_page_config(page_title="NHL Anytime Goal Comparison", layout="wide")
st.title("NHL Anytime Goal Comparison")
st.caption("DraftKings vs FanDuel vs Bet365 • Anytime Goal Scorer • Market-Implied Goals")

try:
    api_key = st.secrets["opticodds"]["api_key"].strip()
except KeyError:
    st.error("OpticOdds API key not found in `.streamlit/secrets.toml`.")
    st.stop()

if "last_auto_refresh" not in st.session_state:
    st.session_state.last_auto_refresh = datetime.now(PACIFIC_TIME)


@st.fragment(run_every=60)
def automatic_refresh():
    elapsed = datetime.now(PACIFIC_TIME) - st.session_state.last_auto_refresh
    if elapsed >= timedelta(seconds=60):
        st.session_state.last_auto_refresh = datetime.now(PACIFIC_TIME)
        st.rerun()


automatic_refresh()


ALL_GAMES = "__all_games__"
PRICE_GAP_LIMIT = 20
FD_PRICE_GAP_COLUMNS = [
    "Player", "Team", "Game",
    "DK Odds", "FD Odds",
    "DK Implied %", "FD Implied %",
    "FD Difference",
]

BET365_PRICE_GAP_COLUMNS = [
    "Player", "Team", "Game",
    "DK Odds", "Bet365 Odds",
    "DK Implied %", "Bet365 Implied %",
    "Bet365 Difference",
]

COMBINED_PRICE_GAP_COLUMNS = [
    "Player", "Team", "Game",
    "DK Odds", "FD Odds", "Bet365 Odds",
    "DK Implied %", "FD/Bet365 Implied %",
    "FD/Bet365 Difference",
]

# Each option compares DK against a comparison book's implied probability.
PRICE_GAP_COMPARISONS = {
    "FD/Bet365 Combined": {
        "label": "FD/Bet365",
        "implied_column": "FD/Bet365 Implied %",
        "difference_column": "FD/Bet365 Difference",
        "columns": COMBINED_PRICE_GAP_COLUMNS,
    },
    "FD Only": {
        "label": "FD",
        "implied_column": "FD Implied %",
        "difference_column": "FD Difference",
        "columns": FD_PRICE_GAP_COLUMNS,
    },
    "Bet365 Only": {
        "label": "Bet365",
        "implied_column": "Bet365 Implied %",
        "difference_column": "Bet365 Difference",
        "columns": BET365_PRICE_GAP_COLUMNS,
    },
}


def format_event_label(event: dict) -> str:
    return (
        f"{event['away_team']} @ {event['home_team']} — "
        f"{event_start_time(event).strftime('%I:%M %p PT')}"
    )


def load_game_odds(event_id: str):
    odds_payload, _ = get_anytime_goal_odds(api_key, event_id)
    home_team = odds_payload["home_team"]
    away_team = odds_payload["away_team"]
    player_team_map = build_player_team_map(home_team, away_team)


    raw_odds = normalize_odds(odds_payload, player_team_map)
    raw_odds = add_manual_dk_fallbacks(raw_odds)
    if raw_odds.empty:
        return home_team, away_team, raw_odds, pd.DataFrame()

    team_totals = extract_team_totals(odds_payload, home_team, away_team)
    team_goal_rates = build_team_total_implied_goals(team_totals)

    bet365_team_rates = build_bet365_derived_team_rates(
        odds_payload,
        home_team,
        away_team,
    )

    if not bet365_team_rates.empty:
        team_goal_rates = pd.concat(
            [team_goal_rates, bet365_team_rates],
            ignore_index=True,
        )

    raw_odds = add_player_implied_goals(raw_odds, team_goal_rates)
    return home_team, away_team, raw_odds, team_goal_rates


def display_game(
    event_id: str,
    search_text: str,
    game_data=None,
    retrieved_at=None,
) -> bool:
    if game_data is None:
        try:
            home_team, away_team, raw_odds, team_goal_rates = load_game_odds(event_id)
        except KeyError as error:
            st.error(f"Could not find an NHL team code for this matchup. Missing key: {error}")
            return False
        except requests.exceptions.RequestException as error:
            st.error(f"Could not load the odds or NHL roster data: {error}")
            return False

        retrieved_at = datetime.now(PACIFIC_TIME)
    else:
        home_team, away_team, raw_odds, team_goal_rates = game_data

    if raw_odds.empty:
        st.warning(f"No DraftKings, FanDuel, or Bet365 Anytime Goal Scorer odds were returned for {away_team} @ {home_team}.")
        return False

    matched_odds = raw_odds.loc[raw_odds["Team"] != "Unmatched"].copy()

    if search_text:
        matched_odds = matched_odds.loc[
            matched_odds["Player"].map(normalize_name).str.contains(
                normalize_name(search_text), case=False, na=False, regex=False
            )
        ].copy()
        if matched_odds.empty:
            return False

    st.subheader(f"{away_team} @ {home_team}")
    display_time = retrieved_at or datetime.now(PACIFIC_TIME)
    st.caption(f"Retrieved at {display_time.strftime('%I:%M:%S %p PT')}")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Players", matched_odds["Player"].nunique())
    col2.metric("DraftKings Prices", matched_odds.loc[matched_odds["Book Key"] == "draftkings", "Player"].nunique())
    col3.metric("FanDuel Prices", matched_odds.loc[matched_odds["Book Key"] == "fanduel", "Player"].nunique())
    col4.metric("Bet365 Prices", matched_odds.loc[matched_odds["Book Key"] == "bet365", "Player"].nunique())

    if not search_text:
        st.markdown("#### TEAM IMPLIED GOALS")
        team_summary = build_team_summary(matched_odds, team_goal_rates, home_team, away_team)
        styled_summary = (
            team_summary.style
            .map(sign_color, subset=["DK Gap", "FD Gap", "Bet365 Gap"])
            .format(
                {
                    "DK Team xG": "{:.2f}", "FD Team xG": "{:.2f}",
                    "DK Scorer xG": "{:.2f}", "FD Scorer xG": "{:.2f}",
                    "Bet365 Team xG": "{:.2f}", "Bet365 Scorer xG": "{:.2f}",
                    "DK Gap": "{:+.2f}", "FD Gap": "{:+.2f}",
                    "Bet365 Gap": "{:+.2f}",
                }
            )
        )
        st.dataframe(styled_summary, use_container_width=True, hide_index=True)
        if team_goal_rates.empty:
            st.info("The books did not return full-game team totals for this matchup. Player xG is shown from anytime scorer prices only.")
        else:
            st.caption("Team xG is no-vig implied from the half-goal team total. Scorer xG comes from the anytime scorer board. Player xG is calibrated to Team xG when a team total is available.")
    else:
        st.caption(f"Showing results matching: {search_text}")

    home_odds = matched_odds.loc[matched_odds["Team"] == home_team]
    away_odds = matched_odds.loc[matched_odds["Team"] == away_team]
    if not home_odds.empty:
        display_player_section(home_team, "Home", home_odds)
    if not away_odds.empty:
        display_player_section(away_team, "Away", away_odds)

    if not search_text:
        unmatched_players = raw_odds.loc[raw_odds["Team"] == "Unmatched", "Player"].unique()
        if len(unmatched_players) > 0:
            st.warning(f"{len(unmatched_players)} player(s) could not be roster-matched: {', '.join(unmatched_players)}")
    return True



def render_slate(events: list, selector_label: str, key_prefix: str, slate_name: str):
    if not events:
        st.info(f"There are no upcoming NHL games on {slate_name}.")
        return

    event_lookup = {event["id"]: event for event in events}
    event_ids = list(event_lookup.keys())
    event_options = event_ids
    remembered_key = f"{key_prefix}_selected_event_id"
    remembered_event_id = st.session_state.get(remembered_key)

    selected_event_id = st.selectbox(
        selector_label,
        options=event_options,
        index=event_options.index(remembered_event_id) if remembered_event_id in event_options else 0,
        key=f"{key_prefix}_event_selector",
        format_func=lambda event_id: (
            "All Games" if event_id == ALL_GAMES else format_event_label(event_lookup[event_id])
        ),
    )
    st.session_state[remembered_key] = selected_event_id

    search_key = f"{key_prefix}_player_search"
    player_search = st.text_input(
        "Search player",
        value=st.session_state.get(f"{search_key}_value", ""),
        placeholder="Type a player name...",
        key=search_key,
    ).strip()
    st.session_state[f"{search_key}_value"] = player_search
    selected_event_ids = [selected_event_id]

    games_displayed = 0
    for event_id in selected_event_ids:
        if games_displayed > 0:
            st.divider()
        if display_game(event_id, player_search):
            games_displayed += 1

    if player_search and games_displayed == 0:
        st.info(f'No matched anytime-goal prices found for "{player_search}" on {slate_name}.')

def render_overnight_slate(events: list, selector_label: str):
    if not events:
        st.info("There are no upcoming NHL games on tomorrow’s slate.")
        return

    event_lookup = {event["id"]: event for event in events}
    event_ids = list(event_lookup.keys())

    selected_event_id = st.selectbox(
        selector_label,
        options=event_ids,
        index=0,
        key="overnight_event_selector",
        format_func=lambda event_id: format_event_label(event_lookup[event_id]),
    )

    if st.button("Load Overnight Odds", type="primary", key="load_overnight_odds"):
        try:
            st.session_state["overnight_loaded_game_data"] = load_game_odds(
                selected_event_id
            )
            st.session_state["overnight_loaded_event_id"] = selected_event_id
            st.session_state["overnight_loaded_at"] = datetime.now(PACIFIC_TIME)
        except KeyError as error:
            st.error(
                f"Could not find an NHL team code for this matchup. Missing key: {error}"
            )
        except requests.exceptions.RequestException as error:
            st.error(f"Could not load the odds or NHL roster data: {error}")

    loaded_game_data = st.session_state.get("overnight_loaded_game_data")
    loaded_event_id = st.session_state.get("overnight_loaded_event_id")
    loaded_at = st.session_state.get("overnight_loaded_at")

    if loaded_game_data is not None and loaded_event_id is not None:
        display_game(
            loaded_event_id,
            "",
            game_data=loaded_game_data,
            retrieved_at=loaded_at,
        )

BOOK_ONLY_COLUMNS = [
    "Player",
    "Team",
    "Game",
    "FD Odds",
    "FD Implied %",
]

def build_price_gaps(events: list):
    frames = []
    failed_games = []
    for event in events:
        try:
            home_team, away_team, raw_odds, _ = load_game_odds(event["id"])
        except (KeyError, requests.exceptions.RequestException):
            failed_games.append(f"{event['away_team']} @ {event['home_team']}")
            continue
        if raw_odds.empty:
            continue

        comparison = build_player_comparison(raw_odds)
        player_teams = raw_odds.drop_duplicates("Player").set_index("Player")["Team"]
        comparison["Team"] = comparison["Player"].map(player_teams).map(lambda team: TEAM_CODES.get(team, team))
        comparison["Game"] = f"{TEAM_CODES.get(away_team, away_team)} @ {TEAM_CODES.get(home_team, home_team)}"
        frames.append(comparison)

    if not frames:
        return pd.DataFrame(columns=FD_PRICE_GAP_COLUMNS + BET365_PRICE_GAP_COLUMNS), failed_games

    # Only players priced at both books can have a DK-vs-FD gap.
    gaps = pd.concat(frames, ignore_index=True)
    return gaps, failed_games

def build_book_only_players(events: list, book_key: str):
    frames = []
    failed_games = []

    other_book_key = "draftkings" if book_key == "fanduel" else "fanduel"
    book_prefix = "FD" if book_key == "fanduel" else "DK"
    other_book_prefix = "DK" if book_key == "fanduel" else "FD"
    replacement_column = f"Possible {other_book_prefix} replacement"

    display_columns = [
        "Player",
        "Team",
        "Game",
        f"{book_prefix} Odds",
        f"{book_prefix} Implied %",
        replacement_column,
    ]

    for event in events:
        try:
            home_team, away_team, raw_odds, _ = load_game_odds(event["id"])
        except (KeyError, requests.exceptions.RequestException):
            failed_games.append(f"{event['away_team']} @ {event['home_team']}")
            continue

        if raw_odds.empty:
            continue

        book_odds = raw_odds.loc[
            raw_odds["Book Key"] == book_key
            ].copy()

        other_book_odds = raw_odds.loc[
            raw_odds["Book Key"] == other_book_key
            ].copy()

        book_match_keys = set(book_odds["Player"].map(normalize_name))
        other_book_match_keys = set(other_book_odds["Player"].map(normalize_name))

        book_only = book_odds.loc[
            ~book_odds["Player"].map(normalize_name).isin(other_book_match_keys)
        ].copy()

        other_book_only = other_book_odds.loc[
            ~other_book_odds["Player"].map(normalize_name).isin(book_match_keys)
        ].copy()

        if book_only.empty:
            continue

        possible_replacements = (
            other_book_only.groupby("Team")["Player"]
            .agg(lambda players: ", ".join(sorted(players.unique())))
            .to_dict()
        )

        book_only[replacement_column] = (
            book_only["Team"]
            .map(possible_replacements)
            .fillna("—")
        )

        book_only["Team"] = book_only["Team"].map(
            lambda team: TEAM_CODES.get(team, team)
        )
        book_only["Game"] = (
            f"{TEAM_CODES.get(away_team, away_team)} @ "
            f"{TEAM_CODES.get(home_team, home_team)}"
        )

        book_only = book_only.rename(
            columns={
                "American Odds": f"{book_prefix} Odds",
                "Implied Probability": f"{book_prefix} Implied %",
            }
        )

        frames.append(book_only[display_columns])

    if not frames:
        return pd.DataFrame(columns=display_columns), failed_games, display_columns

    results = pd.concat(frames, ignore_index=True)
    results = results.drop_duplicates(subset=["Player", "Game"])

    return (
        results.sort_values(
            ["Game", f"{book_prefix} Implied %"],
            ascending=[True, False],
        ),
        failed_games,
        display_columns,
    )


def render_book_only_players(slates: dict):
    slate_name = st.radio(
        "Slate",
        options=list(slates.keys()),
        horizontal=True,
        key="book_only_slate",
    )

    player_selection = st.radio(
        "Player availability",
        options=["FD Only Players", "DK Only Players"],
        horizontal=True,
        key="book_only_player_selection",
    )

    book_key = "fanduel" if player_selection == "FD Only Players" else "draftkings"
    book_prefix = "FD" if book_key == "fanduel" else "DK"
    other_book_prefix = "DK" if book_key == "fanduel" else "FD"
    replacement_column = f"Possible {other_book_prefix} replacement"

    book_only, failed_games, display_columns = build_book_only_players(
        slates[slate_name],
        book_key,
    )

    if failed_games:
        st.warning(f"Could not load odds for: {', '.join(failed_games)}")

    if book_only.empty:
        st.info(
            f"{player_selection} are not currently available on the "
            f"{slate_name.lower()} slate."
        )
        return

    st.caption(
        f"{len(book_only)} {player_selection.lower()} • "
        f"Retrieved at {datetime.now(PACIFIC_TIME).strftime('%I:%M:%S %p PT')}"
    )

    styled_book_only = (
        book_only.style
        .map(replacement_highlight, subset=[replacement_column])
        .format(
            {
                f"{book_prefix} Odds": format_american_odds,
                f"{book_prefix} Implied %": "{:.2f}%",
            }
        )
    )

    st.dataframe(
        styled_book_only,
        use_container_width=True,
        hide_index=True,
    )


def display_price_gap_table(gaps: pd.DataFrame, comparison: dict):
    difference_column = comparison["difference_column"]
    formats = {
        "DK Implied %": "{:.2f}%",
        comparison["implied_column"]: "{:.2f}%",
        difference_column: "{:+.2f}%",
    }

    styled_gaps = (
        gaps[comparison["columns"]].style
        .map(sign_color, subset=[difference_column])
        .format(formats)
    )
    st.dataframe(styled_gaps, use_container_width=True, hide_index=True)

#Game Check for NHL Games
def render_price_gaps(slates: dict):
    slate_name = st.radio("Slate", options=list(slates.keys()), horizontal=True, key="price_gap_slate")
    comparison_name = st.radio(
        "Compare DK To",
        options=list(PRICE_GAP_COMPARISONS.keys()),
        horizontal=True,
        key="price_gap_comparison",
    )
    comparison = PRICE_GAP_COMPARISONS[comparison_name]
    label = comparison["label"]
    implied_column = comparison["implied_column"]
    difference_column = comparison["difference_column"]

    events = slates[slate_name]
    if not events:
        st.info(f"There are no upcoming NHL games on {slate_name.lower()}’s slate.")
        return

    gaps, failed_games = build_price_gaps(events)
    if failed_games:
        st.warning(f"Could not load odds for: {', '.join(failed_games)}")
    if gaps.empty:
        st.info("No players currently have anytime-goal prices.")
        return

    # Combined view uses the average of FD and Bet365, so require both books.
    gaps["FD/Bet365 Implied %"] = gaps[["FD Implied %", "Bet365 Implied %"]].mean(axis=1, skipna=False)
    gaps["FD/Bet365 Difference"] = gaps["FD/Bet365 Implied %"] - gaps["DK Implied %"]

    book_gaps = gaps.dropna(subset=["DK Implied %", implied_column])
    if book_gaps.empty:
        st.info(f"No players currently have both a DraftKings and a {label} anytime-goal price.")
        return

    st.caption(
        f"{len(events)} game(s) • {len(book_gaps)} players priced at DK and {label} • "
        f"Retrieved at {datetime.now(PACIFIC_TIME).strftime('%I:%M:%S %p PT')}"
    )

    # Positive difference means the comparison book is shorter than DK,
    # so DK has the longer price.
    dk_longer = book_gaps.loc[book_gaps[difference_column] > 0].nlargest(
        PRICE_GAP_LIMIT, difference_column
    )
    dk_shorter = book_gaps.loc[book_gaps[difference_column] < 0].nsmallest(
        PRICE_GAP_LIMIT, difference_column
    )

    st.markdown(f"#### DK Priced Longer Than {label} (Top {PRICE_GAP_LIMIT})")
    if dk_longer.empty:
        st.info(f"No players where DraftKings is longer than {label}.")
    else:
        display_price_gap_table(dk_longer, comparison)

    st.markdown(f"#### DK Priced Shorter Than {label} (Top {PRICE_GAP_LIMIT})")
    if dk_shorter.empty:
        st.info(f"No players where DraftKings is shorter than {label}.")
    else:
        display_price_gap_table(dk_shorter, comparison)


try:
    all_events = get_nhl_events(api_key)
except requests.exceptions.RequestException as error:
    st.error(f"Could not load NHL events: {error}")
    st.stop()

today = datetime.now(PACIFIC_TIME).date()
tomorrow = today + timedelta(days=1)
all_events = sorted(all_events, key=lambda event: (event["commence_time"], event["id"]))
# Games drop off Today once their listed start time passes, so only pregame matchups remain.
today_events = [event for event in all_events if event_is_on_date(event, today) and event_is_pregame(event)]
tomorrow_events = [event for event in all_events if event_is_on_date(event, tomorrow)]

# on_change="rerun" makes tabs lazy, so only the open tab spends Odds API requests.
today_tab, price_gaps_tab, book_only_tab, overnight_tab = st.tabs(
    ["Today", "Price Gaps", "Missing Players", "Overnight"],
    key="main_tabs",
    on_change="rerun",
)

if today_tab.open:
    with today_tab:
        render_slate(today_events, "Today's NHL Games", "today", "today’s slate")

if price_gaps_tab.open:
    with price_gaps_tab:
        render_price_gaps({"Today": today_events, "Tomorrow": tomorrow_events})

if book_only_tab.open:
    with book_only_tab:
        render_book_only_players(
            {
                "Today": today_events,
                "Tomorrow": tomorrow_events,
            }
        )

if overnight_tab.open:
    with overnight_tab:
        st.markdown(f"### Tomorrow's Slate — {tomorrow.strftime('%a %m/%d')}")
        render_overnight_slate(
            tomorrow_events,
            f"Tomorrow's NHL Games ({tomorrow.strftime('%m/%d')})",
        )
