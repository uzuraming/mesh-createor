"""運用の補助コマンド。

最初の ZIGEN 管理者を作る（本番の Firestore に書く。MMCLOUD_STORE=gcp で実行）:
    python -m mmcloud.cli create-admin --email someone@example.com --name 名前
"""
import argparse
import sys

from .config import build_services
from .domain.errors import ValidationError
from .domain.models import ROLE_ZIGEN
from .domain.users import SYSTEM_ACTOR


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mmcloud")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-admin", help="ZIGEN の管理者アカウントを作る")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    args = parser.parse_args(argv)

    services = build_services()
    if args.cmd == "create-admin":
        try:
            user = services.users.create(SYSTEM_ACTOR, email=args.email, display_name=args.name,
                                         role=ROLE_ZIGEN)
        except ValidationError as e:
            print(f"作れませんでした: {e}", file=sys.stderr)
            return 1
        print(f"作りました: {user.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
