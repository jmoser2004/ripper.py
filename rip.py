import csv, subprocess

proc = subprocess.Popen(
    ["makemkvcon", "-r", "info", "dev:/dev/sr0"],
    stdout=subprocess.PIPE, text=True,
)

titles = {}
for line in proc.stdout:
    if line.startswith("MSG:"):
        print(next(csv.reader([line[4:]]))[3])
    elif line.startswith("TINFO:"):
        t, code, _, value = next(csv.reader([line[6:]]))
        titles.setdefault(int(t), {})[int(code)] = value
proc.wait()

for t, info in titles.items():
    print(t, info.get(9), info.get(10), info.get(27))