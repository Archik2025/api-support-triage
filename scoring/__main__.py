import argparse
import sys

from scoring import expected, review, score

parser = argparse.ArgumentParser(prog="scoring", description="Expected answers and scores. The triage code never reads these.")
commands = parser.add_subparsers(dest="command", required=True)
commands.add_parser("check", help="check the expected answers")
commands.add_parser("review", help="write the owner's review page")
run = commands.add_parser("run", help="run one method on a set of tickets")
run.add_argument("--method", choices=score.METHODS, required=True)
run.add_argument("--split", choices=["dev", "holdout"], default="dev")
run.add_argument("--repeats", type=int, default=1)
run.add_argument("--only", nargs="*", help="such as T-005")
run.add_argument("--yes", action="store_true", help="the owner approved this many Claude runs")
rep = commands.add_parser("report", help="write the comparison")
rep.add_argument("--split", choices=["dev", "holdout"], default="dev")
args = parser.parse_args()

if args.command == "check":
    problems = expected.check()
    print("\n".join(problems) or "Passed: expected answers are valid.")
    sys.exit(bool(problems))
elif args.command == "review":
    print(f"Wrote {review.write()}")
elif args.command == "run":
    message = score.run(args.method, args.split, args.repeats, args.only, args.yes)
    print(message)
    sys.exit(message.startswith("Not run"))
else:
    print(f"Wrote {score.report(args.split) or 'nothing. Run a method first'}")
