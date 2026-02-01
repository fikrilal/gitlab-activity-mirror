import argparse

from gitlab_sync.app.backfill import run_backfill
from gitlab_sync.app.cleanup import run_cleanup
from gitlab_sync.app.mirror import run_mirror
from gitlab_sync.app.report import run_report
from gitlab_sync.app.verify import run_verify
from gitlab_sync.config import load_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gitlab-sync")
    subparsers = parser.add_subparsers(dest="command", required=False)

    subparsers.add_parser("mirror", help="Mirror recent GitLab commits")
    backfill = subparsers.add_parser("backfill", help="Backfill a date range")
    backfill.add_argument("--start-date", required=True, help="Start date (YYYY-MM-DD)")
    backfill.add_argument("--end-date", required=True, help="End date (YYYY-MM-DD)")

    subparsers.add_parser("cleanup", help="Cleanup logs")
    subparsers.add_parser("report", help="Generate report")
    subparsers.add_parser("verify", help="Verify system integrity")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    if args.command == "mirror":
        try:
            settings = load_settings()
        except ValueError as exc:
            parser.error(str(exc))
            return 2

        return run_mirror(settings)

    if args.command == "backfill":
        try:
            settings = load_settings()
        except ValueError as exc:
            parser.error(str(exc))
            return 2

        return run_backfill(
            settings,
            start_date=args.start_date,
            end_date=args.end_date,
        )

    if args.command == "cleanup":
        return run_cleanup()

    if args.command == "report":
        return run_report()

    if args.command == "verify":
        return run_verify()

    parser.error(f"Command '{args.command}' is not implemented.")
    return 2
