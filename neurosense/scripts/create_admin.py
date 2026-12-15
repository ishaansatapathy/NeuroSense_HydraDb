"""
Create an administrator account. The only way to get the first admin: nobody can claim it through the website.

    python scripts/create_admin.py --email you@example.com --name "Your Name"
    (asks for the password twice; nothing is echoed or stored in shell history)

    echo "the-password" | python scripts/create_admin.py --email you@example.com --password-stdin   # automation
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auth  # noqa: E402
import storage  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--password-stdin", action="store_true", help="read the password from standard input")
    args = ap.parse_args(argv)

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            print("The passwords do not match.")
            return 1

    store = storage.make_store()
    try:
        user = auth.create_account(store, args.email, password, "admin", args.name)
    except storage.AccountExists:
        print("An account with this email already exists.")
        return 1
    except ValueError as e:
        print(f"Not created: {e}")
        return 1
    except storage.StoreUnavailable as e:
        print(f"Database unreachable: {e}")
        return 1
    finally:
        store.close()
    print(f"Admin account created for {user['email']} ({store.kind} storage).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
