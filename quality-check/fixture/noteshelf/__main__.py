import argparse

from noteshelf import report, settings, store


def main(argv=None):
    parser = argparse.ArgumentParser(prog="noteshelf")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("text")
    add.add_argument("--tag", action="append", default=[])
    commands.add_parser("list")
    args = parser.parse_args(argv)

    path = settings.notes_path()
    if args.command == "add":
        print(report.line(store.add(path, args.text, args.tag)))
    else:
        for text in report.lines(store.load(path), settings.page_size()):
            print(text)


if __name__ == "__main__":
    main()
