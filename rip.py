import csv, subprocess, tempfile
from pathlib import Path

proc = subprocess.Popen(
    ["makemkvcon", "-r", "info", "dev:/dev/sr0"],
    stdout=subprocess.PIPE, text=True,
)

titles = {}
for line in proc.stdout:
    if line.startswith("MSG:"):
        print(next(csv.reader([line[4:]]))[3])
    elif line.startswith("TINFO:"):
        t, code, _, value = next(csv.reader([line[6:]], escapechar="\\"))
        titles.setdefault(int(t), {})[int(code)] = value
proc.wait()

for t, info in titles.items():
    print(t, info.get(9), info.get(10), info.get(27))

title = 0

def rip(title, name, year):
    Path(f"/srv/media/movies/{name} ({year})").mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=f"/srv/media/movies/{name} ({year})"))
    proc = subprocess.Popen(
        ["makemkvcon", "-r", "--progress=-same", "mkv", "dev:/dev/sr0", str(title), str(tmp)],
        stdout=subprocess.PIPE, text=True,
    )
    for line in proc.stdout:
        if line.startswith("PRGV:"):
            _, total, top = map(int, line[5:].split(","))
            print(f"\r{total / top:.0%}", end="", flush=True)
    proc.wait()
    return tmp

name = input("Title: ").strip()
year = input("Year: ").strip()

tmp = rip(title, name, year)
files = list(tmp.glob("*.mkv"))
if len(files) != 1:
    raise SystemExit(f"\nRip failed, check {tmp}")

target = tmp.parent / f"{name} ({year}).mkv"
if target.exists():
    raise SystemExit(f"\n{target} already exists, new rip is in {tmp}")

files[0].rename(target)
tmp.rmdir()
subprocess.run(["eject"m "/dev/sr0"])
print(f"\nDone: {target}")