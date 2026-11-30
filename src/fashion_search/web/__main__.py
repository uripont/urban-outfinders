"""Run the web app: uv run python -m fashion_search.web [--port 8088] [--debug] [--demo VISITORS]"""

import argparse
import os

from fashion_search.web import create_app

parser = argparse.ArgumentParser(description="Run the Urban Outfinders web app.")
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8088)  # the course template's port
parser.add_argument("--debug", action="store_true", help="reload on code changes")
parser.add_argument("--demo", type=int, default=0, metavar="VISITORS",
                    help="add this many simulated visitors to the dashboard at start-up")
args = parser.parse_args()

app = create_app()
# With --debug, Flask runs this file twice (a watcher and the server); simulate only in the server.
if args.demo and (not args.debug or os.environ.get("WERKZEUG_RUN_MAIN")):
    from fashion_search.web.demo import simulate

    simulate(app, visitors=args.demo)
    print(f"Added {args.demo} simulated visitors to the dashboard.")
app.run(host=args.host, port=args.port, debug=args.debug)
