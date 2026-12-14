import requests
import berserk
import logging
import time
from typing import Optional

logger = logging.getLogger("chess_transfer")

def get_lichess_client(token: str) -> berserk.Client:
    """Creates an authenticated berserk client."""
    session = berserk.TokenSession(token)
    return berserk.Client(session=session)

def get_lichess_username(client: berserk.Client) -> Optional[str]:
    """Gets the authenticated user's username from the API token."""
    try:
        account = client.account.get()
        return account.get('username')
    except Exception as e:
        logger.error("Failed to get Lichess username (%s)", type(e).__name__)
        return None

def fetch_latest_game(username: str) -> Optional[str]:
    """
    Fetches the latest game PGN for a Lichess user.

    Args:
        username: Lichess username to fetch games for.

    Returns:
        PGN string of the latest game, or None if not found.
    """
    url = f"https://lichess.org/api/games/user/{username}?max=1"
    headers = {'Accept': 'application/x-chess-pgn'}
    try:
        resp = requests.get(url, headers=headers)
        if resp.status_code == 200 and resp.text.strip():
            logger.info(f"Fetched latest game for {username}")
            return resp.text.strip()
        else:
            logger.warning(f"No games found for {username}")
            return None
    except Exception as e:
        logger.error(f"Error fetching latest game: {e}")
        return None

def import_game_to_lichess(client: berserk.Client, pgn: str) -> tuple:
    """
    Imports a PGN to Lichess.
    Handles rate limits by sleeping and retrying once.

    Returns:
        Tuple of (status, lichess_url) where status is one of
        "IMPORTED", "DUPLICATE", "ERROR" and lichess_url is the
        Lichess game URL on success (or None).
    """
    lichess_url = None

    def attempt_import():
        nonlocal lichess_url
        try:
            result = client.games.import_game(pgn)
            lichess_url = result.get('url')
            logger.info(f"Successfully imported game: {lichess_url}")
            return "IMPORTED"
        except berserk.exceptions.ResponseError as e:
            if "Game already imported" in str(e):
                 logger.info("Game already imported (API check), skipping.")
                 return "DUPLICATE"

            if e.status_code == 429 or "Too Many Requests" in str(e):
                return "RATE_LIMIT"

            logger.error("Failed to import game (%s)", type(e).__name__)
            return "ERROR"
        except Exception as e:
            logger.error("Unexpected import error (%s)", type(e).__name__)
            return "ERROR"

    status = attempt_import()

    if status == "RATE_LIMIT":
        logger.warning("Rate limit reached (429). Sleeping for 60 seconds before retrying...")
        time.sleep(60)
        status = attempt_import()
        if status == "RATE_LIMIT":
            logger.error("Rate limit hit again after retry. Skipping this game.")
            return ("ERROR", None)

    return (status, lichess_url)