import os
import logging
import time
from urllib.parse import urlparse
from chess_tools.lib.utils import check_env_var, get_output_dir, get_repo_root
from chess_tools.lib.api.lichess import get_lichess_client, get_lichess_username, import_game_to_lichess
from chess_tools.lib.api.chesscom import get_chesscom_archives, get_games_from_archive
from chess_tools.lib.data.history import load_history, save_history
from chess_tools.analysis.engine import ChessAnalyzer
from chess_tools.analysis.report import generate_markdown_report, generate_html_report, regenerate_index_page
from chess_tools.analysis.drills import update_drills_json
from chess_tools.analysis.history import load_analysis_history, update_analysis_history, save_analysis_history

logger = logging.getLogger("chess_transfer")

MAX_IMPORTS_PER_RUN = 100
DEFAULT_ANALYSIS_LIMIT = 10
MAX_ANALYSIS_LIMIT = 50
IMPORT_DELAY_SECONDS = 6
DUPLICATE_DELAY_SECONDS = 1
ANALYZED_TIME_CLASSES = frozenset({"rapid", "blitz"})
SOFT_RUN_LIMIT_SECONDS = 40 * 60


def analysis_limit():
    """Bound per-run engine work; zero disables analysis."""
    value = os.getenv("MAX_ANALYSES_PER_RUN", str(DEFAULT_ANALYSIS_LIMIT))
    try:
        limit = int(value)
    except ValueError:
        raise SystemExit("MAX_ANALYSES_PER_RUN must be an integer")
    if not 0 <= limit <= MAX_ANALYSIS_LIMIT:
        raise SystemExit("MAX_ANALYSES_PER_RUN must be between 0 and 50")
    return limit


def run_sync_pipeline():
    """Import completed games and analyze a bounded backlog of eligible games."""
    deadline = time.monotonic() + SOFT_RUN_LIMIT_SECONDS
    lichess_token = check_env_var("LICHESS_TOKEN")
    chesscom_username = check_env_var("CHESSCOM_USERNAME")
    limit = analysis_limit()
    stockfish_path = os.getenv("STOCKFISH_PATH")
    if limit and not stockfish_path:
        logger.warning("Skipping analysis: STOCKFISH_PATH not set.")
        limit = 0

    client = get_lichess_client(lichess_token)
    if not get_lichess_username(client):
        logger.error("Could not determine Lichess username from token. Aborting.")
        raise SystemExit(1)

    history = load_history()
    imported_ids = set(history.get("imported_ids", []))
    analyzed_ids = set(history.get("analyzed_ids", []))
    # Migrate the old single-game marker without reanalyzing that game.
    if history.get("last_analyzed_id"):
        analyzed_ids.add(history["last_analyzed_id"])
    lichess_url_map = history.get("lichess_urls", {})
    history["analyzed_ids"] = sorted(analyzed_ids)
    history["lichess_urls"] = lichess_url_map
    candidates = {}
    attempts = 0

    def checkpoint():
        history["imported_ids"] = sorted(imported_ids)
        history["analyzed_ids"] = sorted(analyzed_ids)
        save_history(history)

    for archive_url in sorted(get_chesscom_archives(chesscom_username), reverse=True):
        if time.monotonic() >= deadline:
            break
        games = get_games_from_archive(archive_url, chesscom_username)
        for game in sorted(games, key=lambda g: g.get("end_time") or 0, reverse=True):
            if time.monotonic() >= deadline:
                break
            url, pgn = game.get("url"), game.get("pgn")
            if not url or not pgn:
                continue
            game_id = urlparse(url).path.rstrip("/").split("/")[-1]
            if not game_id:
                continue

            if game_id not in imported_ids and attempts < MAX_IMPORTS_PER_RUN:
                attempts += 1
                status, lichess_url = import_game_to_lichess(client, pgn)
                if status in ("IMPORTED", "DUPLICATE"):
                    imported_ids.add(game_id)
                    if lichess_url:
                        lichess_url_map[game_id] = lichess_url
                    checkpoint()
                time.sleep(IMPORT_DELAY_SECONDS if status == "IMPORTED" else DUPLICATE_DELAY_SECONDS)

            # Older imports are eligible too, even when no new games were imported.
            if (game_id in imported_ids and game_id not in analyzed_ids
                    and game.get("time_class") in ANALYZED_TIME_CLASSES
                    and len(candidates) < limit):
                candidates.setdefault(game_id, (game.get("end_time") or 0, pgn))

            if attempts >= MAX_IMPORTS_PER_RUN and len(candidates) >= limit:
                break
        if attempts >= MAX_IMPORTS_PER_RUN and len(candidates) >= limit:
            break

    checkpoint()
    logger.info("Sync: %d import attempts; %d games queued for analysis.", attempts, len(candidates))
    if not candidates:
        return

    repo = get_repo_root()
    html_dir = str(repo / "docs" / "analysis")
    history_path = str(repo / "docs" / "analysis" / "history.json")
    drills_path = str(repo / "docs" / "drills" / "drills.json")
    analysis_history = load_analysis_history(history_path)
    output_dir = get_output_dir("analysis")
    completed = 0
    try:
        with ChessAnalyzer(stockfish_path) as analyzer:
            # Select newest outstanding games, process each batch chronologically.
            for game_id, (_, pgn) in sorted(candidates.items(), key=lambda item: item[1][0]):
                if time.monotonic() >= deadline:
                    logger.info("Analysis time budget reached; remaining games deferred.")
                    break
                try:
                    moments, metadata, move_evals = analyzer.analyze_game(
                        pgn, hero_username=chesscom_username
                    )
                    metadata = {**metadata, "ChesscomGameId": game_id}
                    generate_markdown_report(moments, metadata, output_dir=output_dir)
                    generate_html_report(moments, metadata, output_dir=html_dir,
                                         move_evals=move_evals,
                                         lichess_url=lichess_url_map.get(game_id))
                    update_drills_json(drills_path, moments, metadata)
                    regenerate_index_page(html_dir)
                    update_analysis_history(analysis_history, moments, metadata)
                    save_analysis_history(analysis_history, history_path)
                    analyzed_ids.add(game_id)
                    history["last_analyzed_id"] = game_id
                    checkpoint()
                    completed += 1
                    logger.info("Analyzed game %s (%d/%d).", game_id, completed, len(candidates))
                except Exception as exc:
                    logger.error("Analysis of game %s failed (%s); will retry on a later sync.",
                                 game_id, type(exc).__name__)
    except Exception as exc:
        logger.error("Engine batch failed (%s).", type(exc).__name__)
    logger.info("Analysis batch complete: %d/%d games.", completed, len(candidates))
