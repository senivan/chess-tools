# Chess.com to Lichess Sync & Analysis

Imports completed Chess.com games into Lichess, deduplicates imports, and analyzes the latest eligible rapid/blitz game with Stockfish. Generates reports, CLAMP statistics and blunder drills. No Gemini or GitHub PAT required.

## Setup for this fork

1. Create a dedicated Lichess API token at https://lichess.org/account/oauth/token with only the game-import scope.
2. In Settings → Secrets and variables → Actions, create repository secret `LICHESS_TOKEN`. Do not put it in a file, browser storage, logs or a commit.
3. Optional repository variable `CHESSCOM_USERNAME` overrides the default `ivansen228`.
4. Enable Actions in the fork and manually run **Sync Chess Games** on main. Review the logs and imports.
5. Set repository variable `ENABLE_CHESS_SYNC` to `true` to allow scheduled hourly runs. Without this variable, scheduled runs skip the sync job.

The sync job has read-only GitHub permissions and receives the Lichess secret only during the sync step. A separate publication job without the Lichess secret commits only generated game data using the built-in repository-scoped GitHub token. Runs are serialized. The default branch may need to allow that bot to push generated data.

**Privacy:** this repository is public; imported games on Lichess and reports, drill files, import IDs and analysis history committed here may be public. Do not use this workflow for private data. Git history retains earlier versions. The dashboard never requests a GitHub PAT. If you previously entered one into the old dashboard, revoke it in GitHub and clear the site's browser storage.

## Local development

Use Python 3.12. Install Stockfish separately.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install --no-deps -r requirements.txt
python -m pip check
cp .env.example .env
# Fill in your token, username and local Stockfish path in .env (gitignored).
PYTHONPATH=src:. python -m pytest tests/
PYTHONPATH=src:. python run_sync.py
```

For offline analysis of an existing PGN, run `python run_analysis.py path/to/game.pgn` with STOCKFISH_PATH set.

## Dependency maintenance

Dependencies and Actions are version-pinned; Python packages are not yet hash-locked. Before adding a secret or upgrading dependencies, run the CI tests, check the resolved environment, and audit with pip-audit in a separate tooling environment. Generate a reviewed hash lock using pip-tools (`pip-compile --generate-hashes`) before requiring hashes at installation. Never enable automatic dependency upgrades in a credentialed sync job without reviewing changes.

## Upstream

Forked from https://github.com/e-riveras/chess-tools. Imported upstream game reports and personal training history were removed from the current tree; upstream history remains intact.
