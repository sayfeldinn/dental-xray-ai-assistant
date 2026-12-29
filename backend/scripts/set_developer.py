"""
Give an account the developer role, or take it away. Developers see the training dashboard
(the "Training data" page, GET /api/v1/training/summary) across all clinics; dentists never do.

    cd backend && python -m scripts.set_developer --email dev@team.eg
    cd backend && python -m scripts.set_developer --email dev@team.eg --remove

The role lives in the account's app_metadata, which users cannot edit. It reaches the app in the
sign-in token, so the person must sign out and in again afterwards. Uses the service-role key.
"""

import argparse
import sys

from app.core.auth import DEVELOPER_ROLE

from scripts.auth_admin import find_user, set_app_metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--email", required=True)
    parser.add_argument("--remove", action="store_true", help="Take the developer role away")
    args = parser.parse_args()

    user = find_user(args.email)
    if not user:
        print(f"No account for {args.email}", file=sys.stderr)
        return 1
    set_app_metadata(user["id"], {"role": None if args.remove else DEVELOPER_ROLE})
    state = "no longer a developer" if args.remove else "now a developer"
    print(f"{args.email} is {state}. They must sign out and in again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
