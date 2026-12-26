import argparse
import csv
import shutil
import subprocess
import tempfile
from pathlib import Path

DEVICE = "/dev/sr0"
MOVIES_DIR = Path("/srv/media/movies")

# TINFO attribute codes
DURATION, SIZE, FILENAME = 9, 10, 27

LABEL_WIDTH = 30  # columns reserved for phase names beside the progress bars


def makemkv(*args):
    """Run makemkvcon in robot mode, yielding (message type, fields) per line."""
    with subprocess.Popen(
        ["makemkvcon", "-r", *args], stdout=subprocess.PIPE, text=True
    ) as proc:
        for line in proc.stdout:
            kind, sep, rest = line.rstrip("\n").partition(":")
            if sep:
                yield kind, next(csv.reader([rest], escapechar="\\"), [])


def draw_progress(label, fraction):
    """Redraw the progress bar in place, always fitting on one terminal line."""
    # Writing in the last column can wrap the line, which would break "\r".
    width = shutil.get_terminal_size().columns - 1
    percent = f" {fraction:4.0%}"
    # Pad labels to the same width so stacked bars line up.
    label_width = min(LABEL_WIDTH, width // 2)
    label = label[:label_width].ljust(label_width)
    bar_width = min(40, width - len(label) - len(percent) - 3)
    bar = ""
    if bar_width > 0:
        filled = int(bar_width * fraction)
        bar = f" [{'#' * filled}{'-' * (bar_width - filled)}]"
    # "\033[K" clears anything left over from a longer previous line.
    print(f"\r{label}{bar}{percent}\033[K", end="", flush=True)


def scan():
    """Print makemkvcon's messages and return {title: {attribute code: value}}."""
    titles = {}
    for kind, fields in makemkv("info", f"dev:{DEVICE}"):
        if kind == "MSG":
            print(fields[3])
        elif kind == "TINFO":
            title, code, _, value = fields
            titles.setdefault(int(title), {})[int(code)] = value
    return titles


def rip(title, dest):
    """Rip a title into dest, stacking one progress bar per phase."""
    label = "Starting"
    drawn = False
    try:
        for kind, fields in makemkv(
            "--progress=-same", "mkv", f"dev:{DEVICE}", str(title), str(dest)
        ):
            if kind == "PRGT":  # a new phase; progress restarts from 0
                if drawn and fields[2] != label:
                    print()  # keep the finished bar and start a new one below
                    drawn = False
                label = fields[2]
            elif kind == "PRGV":
                _, total, maximum = map(int, fields)
                draw_progress(label, total / maximum)
                drawn = True
    finally:
        if drawn:
            print()


def choose_title(titles):
    """List the disc's titles and ask until a listed number is entered."""
    for title, info in titles.items():
        print(title, info.get(DURATION), info.get(SIZE), info.get(FILENAME))
    while True:
        choice = input("Title number to rip: ").strip()
        if choice.isdecimal() and int(choice) in titles:
            return int(choice)
        print("Please enter one of the title numbers listed above.")


def title_number(value):
    if not value.isdecimal():
        raise argparse.ArgumentTypeError(f"invalid title number: {value!r}")
    return int(value)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Rip a movie from disc with MakeMKV.",
        epilog="You will be asked for the title, name or year if not given.",
    )
    parser.add_argument(
        "-t", "--title", type=title_number, metavar="N",
        help="disc title number to rip (skips the disc scan)",
    )
    parser.add_argument("-n", "--name", help="movie name")
    parser.add_argument("-y", "--year", help="release year")
    parser.add_argument(
        "--no-eject", dest="eject", action="store_false",
        help="leave the disc in the drive when finished",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    title = args.title
    if title is None:
        titles = scan()
        if not titles:
            raise SystemExit("No titles found on the disc")
        title = choose_title(titles)

    name = (args.name or input("Movie name: ")).strip()
    year = (args.year or input("Year: ")).strip()

    movie = f"{name} ({year})"
    movie_dir = MOVIES_DIR / movie
    movie_dir.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=movie_dir))

    rip(title, tmp)

    files = list(tmp.glob("*.mkv"))
    if len(files) != 1:
        raise SystemExit(f"Rip failed, check {tmp}")

    target = movie_dir / f"{movie}.mkv"
    if target.exists():
        raise SystemExit(f"{target} already exists, new rip is in {tmp}")

    files[0].rename(target)
    tmp.rmdir()
    if args.eject:
        subprocess.run(["eject", DEVICE])
    print(f"Done: {target}")


if __name__ == "__main__":
    main()
