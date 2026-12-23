import argparse
import os
import sys
from pathlib import Path

from triage import check, connect, data, own
from triage.engine import Triage, UnknownTicket
from triage.zendesk import ZendeskError


def show(c) -> None:
    a = c.account or {}
    print(f"\n{c.ticket_id}  {c.subject}\n  Customer: {a.get('company', 'not known')}, {a.get('plan', 'no')} plan. Allowance: {a.get('monthly_allowance', '-')}")
    print(f"  Calls:    {c.calls_total} in the last days, {c.calls_failed} failed")
    for name, lines in c.proven_failures.items():
        print(f"  Proven:   {name.replace('_', ' ')}")
        print("".join(f"            {line}\n" for line in lines), end="")
    for label, lines in (("Escalate:", c.must_escalate), ("Warning:", c.warnings)):
        for line in lines:
            print(f"  {label:<9} {line}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="triage", description="API support triage. No model inside. Without --data it uses made-up sample data.")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="write a triage.yaml to fill in for your own data")
    init.add_argument("folder", type=Path)
    link = commands.add_parser("connect", help="connect your API docs from links or files")
    link.add_argument("folder", type=Path)
    link.add_argument("--spec", help="an OpenAPI file or link")
    link.add_argument("--docs", nargs="+", default=[], help="docs pages: links, files, or one folder")
    checker = commands.add_parser("check", help="check the data, and say what it can prove")
    run = commands.add_parser("run", help="show the facts for one ticket, or all of them")
    run.add_argument("--ticket", help="such as T-005")
    run.add_argument("--json", action="store_true")
    serve = commands.add_parser("serve", help="connect to an assistant such as Claude")
    serve.add_argument("--home", type=Path, help="a folder that the assistant fills in with you, through its setup tools")
    for command in (checker, run, serve):
        command.add_argument("--data", type=Path, default=os.environ.get("TRIAGE_DATA"), help="the folder that holds your triage.yaml")
    args = parser.parse_args()
    if args.command == "init":
        print(own.init(args.folder))
        return 0
    if args.command == "connect":
        try:
            print(connect.connect(args.folder.expanduser(), args.spec, args.docs))
        except own.OwnDataError as e:
            print(f"FIX  {e}", file=sys.stderr)
            return 1
        print("\n".join(f"-    {n}" for n in own.check(args.folder.expanduser())[1]))
        return 0
    if args.command == "serve" and args.home:
        from triage import server
        server.main_home(args.home.expanduser())
        return 0
    root = Path(args.data).expanduser() if args.data else data.DATA
    if args.data and not (root / own.SETTINGS).exists():
        print(f"There is no {own.SETTINGS} in {root}. Make one with: python -m triage init {root}", file=sys.stderr)
        return 1
    if args.command == "check" and args.data:
        problems, notes = own.check(root)
        print("\n".join([*(f"FIX  {p}" for p in problems), *(f"-    {n}" for n in notes)]))
        print("Not ready. Fix the lines marked FIX." if problems else "Ready.")
        return 1 if problems else 0
    try:
        return act(args, root)
    except (own.OwnDataError, ZendeskError, UnknownTicket) as e:
        print(e, file=sys.stderr)
        return 1


def act(args, root: Path) -> int:
    if args.command == "serve":
        from triage import server
        server.main(root)
        return 0
    if args.command == "run":
        triage = Triage(root)
        ids = [args.ticket] if args.ticket else [t["ticket_id"] for t in triage.list_tickets()] if triage.source else list(triage.tickets)
        for r in (triage.case(triage.ticket(t)) for t in ids):
            print(r.model_dump_json(indent=2)) if args.json else show(r)
        return 0
    errors, summary = check.run()
    for e in errors:
        print(f"ERROR {e}")
    print(f"Failed: {len(errors)} problems." if errors else f"Passed: {summary}.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
