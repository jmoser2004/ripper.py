import argparse
import csv
import shutil
import subprocess
import tempfile
import time
from datetime import timedelta
from pathlib import Path

DEVICE = "/dev/sr0"
MOVIES_DIR = Path("/srv/media/movies")

# TINFO attribute codes
DURATION, SIZE, FILENAME = 9, 10, 27

LABEL_WIDTH = 30  # columns reserved for phase names beside the progress bars
TIME_WIDTH = len(" 0:00:00 left")
MIN_ESTIMATE_SECONDS = 5  # earlier estimates are too erratic to show


def makemkv(*args):
    """Run makemkvcon in robot mode, yielding (message type, fields) per line."""
    with subprocess.Popen(
        ["makemkvcon", "-r", *args], stdout=subprocess.PIPE, text=True
    ) as proc:
        for line in proc.stdout:
            kind, sep, rest = line.rstrip("\n").partition(":")
            if sep:
                yield kind, next(csv.reader([rest], escapechar="\\"), [])


def time_left(elapsed, fraction):
    """Estimate a phase's remaining time from its average speed so far."""
    if elapsed < MIN_ESTIMATE_SECONDS or fraction <= 0:
        return ""
    remaining = elapsed * (1 - fraction) / fraction
    return f"{timedelta(seconds=round(remaining))} left"


def draw_progress(label, fraction, time_text):
    """Redraw the progress bar in place, always fitting on one terminal line."""
    # Writing in the last column can wrap the line, which would break "\r".
    width = shutil.get_terminal_size().columns - 1
    # Pad labels to the same width so stacked bars line up.
    label_width = min(LABEL_WIDTH, width // 2)
    label = label[:label_width].ljust(label_width)
    percent = f" {fraction:4.0%}"
    bar_space = width - len(label) - len(percent) - len(" []")
    # Show the time only if that still leaves room for a useful bar.
    if bar_space - TIME_WIDTH >= 10:
        bar_space -= TIME_WIDTH
        percent += f" {time_text}"
    bar_width = min(40, bar_space)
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
    label = None  # current phase, once MakeMKV has announced one
    start = time.monotonic()
    fraction = None  # progress of the current phase, once its bar is drawn

    def finish_bar():
        """Swap the bar's estimate for the time taken and move below it."""
        if fraction is not None:
            elapsed = timedelta(seconds=round(time.monotonic() - start))
            draw_progress(label, fraction, str(elapsed))
            print()

    try:
        for kind, fields in makemkv(
            "--progress=-same", "mkv", f"dev:{DEVICE}", str(title), str(dest)
        ):
            if kind == "PRGT" and fields[2] != label:
                # A new phase; progress restarts from 0.
                finish_bar()
                label = fields[2]
                start = time.monotonic()
                fraction = None
            elif kind == "PRGV" and label is not None:
                _, total, maximum = map(int, fields)
                # MakeMKV resets progress to 0 before announcing the next phase,
                # so never let the current phase's bar go backwards.
                fraction = max(fraction or 0, total / maximum)
                elapsed = time.monotonic() - start
                draw_progress(label, fraction, time_left(elapsed, fraction))
    finally:
        finish_bar()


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
