import csv, subprocess

out = subprocess.run(
    ["makemkvcon", "-r", "info", "dev:/dev/sr0"],
    capture_output=True, text=True,
).stdout

titles = {}
for line in out.splitlines():
    if line.startswith("TINFO:"):
        t, code, _, value = next(csv.reader([line[6:]]))
        titles.setdefault(int(t), {})[int(code)] = value

for t, info in titles.items():
    print(t, info.get(9), info.get(10), info.get(27))