import requests
import logging
from typing import List, Dict

logger = logging.getLogger("chess_transfer")

def get_chesscom_archives(username: str) -> List[str]:
    """Fetches the list of monthly archives for a Chess.com user."""
    url = f"https://api.chess.com/pub/player/{username}/games/archives"
    headers = {
        'User-Agent': f'ChessTransferBot/1.0 ({username})'
    }
    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json().get('archives', [])
    except requests.RequestException as e:
        logger.error(f"Error fetching Chess.com archives: {e}")
        return []

def get_games_from_archive(archive_url: str, username: str = "chess_transfer") -> List[Dict]:
    """Fetches games from a specific Chess.com archive URL."""
    headers = {
        'User-Agent': f'ChessTransferBot/1.0 ({username})'
    }
    try:
        response = requests.get(archive_url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json().get('games', [])
    except requests.RequestException as e:
        logger.error(f"Error fetching games from archive {archive_url}: {e}")
        return []
