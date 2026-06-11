"""
Entry point.

Usage:
  python run.py pipeline      # Run the scrape + enrich pipeline once
  python run.py digest        # Send the Slack digest now
  python run.py email-digest  # Send the email digest now
  python run.py schedule      # Start the scheduler (default)
"""
import sys
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s -- %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "schedule"

    if command == "pipeline":
        from agent.pipeline import run
        run()

    elif command == "digest":
        from agent.digest import send
        send()

    elif command == "email-digest":
        from agent.email_digest import send
        send()

    elif command == "schedule":
        from agent.scheduler import start
        start()

    else:
        print(__doc__)
        sys.exit(1)
