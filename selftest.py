#!/usr/bin/env python3
"""Offline check: complete two-way trades between our own host and joiner over loopback, with Pokemon
PKHeX builds for the test. No Wi-Fi takeover, no root, no keys, no console. Takes about a minute.
Proves the install works; it does not prove a real Switch will accept a trade."""
import os, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path.home() / "pokeldn"
PY = ROOT / ".venv/bin/python"
if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
    os.execv(PY, [str(PY), __file__])
tmp = tempfile.TemporaryDirectory(prefix="pokeldn-selftest-")
W = Path(tmp.name)
os.environ.update(POKELDN_DATA=str(W / "data"), PYTHONUNBUFFERED="1", DOTNET_CLI_TELEMETRY_OPTOUT="1",
                  DOTNET_ROOT=str(Path.home() / ".local/share/pokeldn-toolchain/dotnet"))
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "bin")]
from pokeldn.app import catalog, command, settings
from pokeldn.pokemon import SERVICE, summary
from test_swsh_trade_payload import a_payload

# Our SwSh tools each wait for the other's party snapshot (a console sends its own), so the host gets one.
(W / "snap.bin").write_bytes(a_payload(count=4))
trainer = {"ot": "Tester", "tid": 12345, "sid": 1234, "gender": 0, "language": 2}
SENT = {("swsh", "host"): 831, ("swsh", "join"): 819, ("sv", "host"): 915, ("sv", "join"): 921}
EXT = {"swsh": "pk8", "sv": "pk9"}
for (game, side), species in SENT.items():
    made = SERVICE.make(game, species, trainer, level=25)
    (W / f"{game}-{side}.{EXT[game]}").write_bytes(Path(made["file"]).read_bytes())
LAN = ["--lan-broadcast", "127.255.255.255"]
RUNS = {  # name: (game, tools, flag for the offer, flag for the result, host extras, join extras)
    "Sword/Shield, LAN mode": ("swsh", ("swsh-lan-host", "swsh-lan"), "--offer-file", ("--received", "--save-offered"),
        ["--our-ip", "127.0.0.2", *LAN, "--snapshot", str(W / "snap.bin"), "--accept-first", "--seconds", "45"],
        ["--lan", "127.0.0.2", "--our-ip", "127.0.0.3", *LAN, "--hold", "40"]),
    "Scarlet/Violet": ("sv", ("sv-host", "sv-join"), "--trade-offer", ("--offer-out", "--offer-out"),
        ["--ip-host", "--our-ip", "127.0.0.4", "--seconds", "50"],
        ["--ip-join", "--host-ip", "127.0.0.4", "--our-ip", "127.0.0.5", "--seconds", "45", "--hold", "40"]),
}
TOOLS = {t.key: t for game in catalog.GAMES for t in game.tools}

def start(name, i):
    game, keys, offer, out, *extra = RUNS[name]
    side = ("host", "join")[i]
    prof = settings.Settings(received=str(W), capture=False)
    args = command.build(TOOLS[keys[i]], {offer: [{"file": str(W / f"{game}-{side}.{EXT[game]}"), "source": "file"}]},
                         {}, prof, side)
    args += extra[i] + ["--hold-after-trade", "3", out[i], str(W / f"{game}-{side}-got.{EXT[game]}")]
    log = open(W / f"{game}-{side}.log", "w")
    return subprocess.Popen([PY, TOOLS[keys[i]].script, *args], stdout=log, stderr=subprocess.STDOUT)

procs = [start(n, 0) for n in RUNS]
time.sleep(2)
procs += [start(n, 1) for n in RUNS]
end = time.time() + 75
for p in procs:
    try: p.wait(max(0.1, end - time.time()))
    except subprocess.TimeoutExpired: p.kill()
failed = False
for name, (game, *_rest) in RUNS.items():
    for side, other in (("host", "join"), ("join", "host")):
        got = W / f"{game}-{side}-got.{EXT[game]}"
        good = False
        if got.exists():
            want = SERVICE.check(game, str(W / f"{game}-{other}.{EXT[game]}"))
            reply = SERVICE.check(game, str(got))
            good = reply["legal"] and summary(reply) == summary(want)
        print(f"{'PASS' if good else 'FAIL'}  {name}: {side} received {summary(reply) if got.exists() else 'nothing'}")
        if not good:
            failed = True
            print("      " + "\n      ".join((W / f"{game}-{side}.log").read_text(errors="replace").splitlines()[-8:]))
sys.exit(failed)
