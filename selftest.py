#!/usr/bin/env python3
"""Offline check: complete two-way trades between our own host and joiner over loopback, with Pokemon
PKHeX builds for the test, then the launcher itself: its Sword/Shield trades in both roles and what it refuses.
No Wi-Fi takeover, no root, no keys, no console. Takes about a minute.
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

# The launcher's own Sword/Shield trades, each against the other tool. Its home folder is a temporary one, so
# nothing reaches ~/PokemonTrades and no prod.keys exist.
LAUNCH = {  # launcher mode: (our tool on the other side, its address, extras for the launcher, extras for that tool)
    "join": ("swsh-lan-host", ["--lan", "127.0.0.6", "--our-ip", "127.0.0.7", *LAN, "--hold", "40"],
             ["--our-ip", "127.0.0.6", *LAN, "--snapshot", str(W / "snap.bin"), "--accept-first", "--seconds", "45"]),
    "host": ("swsh-lan", ["--our-ip", "127.0.0.8", *LAN, "--snapshot", str(W / "snap.bin"), "--accept-first",
                          "--seconds", "45"],
             ["--lan", "127.0.0.8", "--our-ip", "127.0.0.9", *LAN, "--hold", "40"]),
}
DRIVE = """import sys; sys.path.insert(0, sys.argv[1]); import trade
for d in (trade.OUTGOING, trade.INCOMING, trade.BACKUPS, trade.LOGS): d.mkdir(parents=True, exist_ok=True)
trade.swsh_ready = lambda mode: True    # its port check would see this test's other trades
sys.exit(trade.swsh_live(sys.argv[2], sys.argv[3], sys.argv[4:]))"""

def launcher(mode):
    home = W / f"home-{mode}"; home.mkdir()
    log = open(W / f"launcher-{mode}.log", "w")
    return subprocess.Popen([PY, "-c", DRIVE, str(ROOT / "steamos"), str(W / "swsh-join.pk8"), mode,
                             *LAUNCH[mode][1], "--hold-after-trade", "3"], cwd=W, stdout=log, stderr=subprocess.STDOUT,
                            env={**os.environ, "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"})

def partner(mode):
    key, _, extra = LAUNCH[mode]
    out = "--received" if key == "swsh-lan-host" else "--save-offered"
    args = command.build(TOOLS[key], {"--offer-file": [{"file": str(W / "swsh-host.pk8"), "source": "file"}]}, {},
                         settings.Settings(received=str(W), capture=False), f"partner-{mode}")
    args += [*extra, "--hold-after-trade", "3", out, str(W / f"partner-{mode}-got.pk8")]
    log = open(W / f"partner-{mode}.log", "w")
    return subprocess.Popen([PY, TOOLS[key].script, *args], stdout=log, stderr=subprocess.STDOUT)

procs = [start(n, 0) for n in RUNS] + [partner("join"), launcher("host")]
time.sleep(5)
procs += [start(n, 1) for n in RUNS] + [partner("host"), launcher("join")]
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

def verdict(good, text, detail=""):
    global failed
    print(f"{'PASS' if good else 'FAIL'}  {text}")
    if not good:
        failed = True
        print("      " + "\n      ".join(detail.splitlines()[-12:]))

def same(a, b):
    """Whether two Pokemon files hold the same legal Pokemon."""
    if not (a.exists() and b.exists()): return False
    x, y = SERVICE.check("swsh", str(a)), SERVICE.check("swsh", str(b))
    return x["legal"] and all(x[k] == y[k] for k in ("species_id", "pid", "encryption_constant", "ot", "tracker", "move_ids"))

for mode in LAUNCH:
    trades = W / f"home-{mode}" / "PokemonTrades"
    got = list((trades / "Incoming").glob("swsh-*.pk8"))
    text = (W / f"launcher-{mode}.log").read_text(errors="replace")
    good = (len(got) == 1 and same(got[0], W / "swsh-host.pk8") and same(W / f"partner-{mode}-got.pk8", W / "swsh-join.pk8")
            and len(list((trades / "Backups").glob("sent-*.pk8"))) == len(list((trades / "Backups").glob("received-*.pk8"))) == 1
            and len(list((trades / "Logs").glob("swsh-*.log"))) == 1)
    verdict(good, f"launcher, Sword/Shield {mode} mode: both Pokemon arrived unchanged; Incoming, Backups and Logs filled",
            text + (W / f"partner-{mode}.log").read_text(errors="replace"))

os.environ["HOME"] = str(W / "home-checks")
sys.path.insert(0, str(ROOT / "steamos"))
import contextlib, io
import trade
for folder in (trade.INCOMING, trade.BACKUPS, trade.LOGS): folder.mkdir(parents=True)
pk8, pk9 = (W / "swsh-host.pk8").read_bytes(), (W / "sv-host.pk9").read_bytes()
damaged = bytearray(pk8); damaged[100] ^= 0xFF
from pokeldn import gen8
from pokeldn.pokemon import entity_bytes
illegal = gen8.encrypt(gen8.write(gen8.load(pk8), moves=(1, 2, 3, 4)))
CASES = [  # (what, file name, bytes, check, accepted, words the message must have)
    ("good .pk8", "good.pk8", pk8, trade.swsh_check, True, "sent exactly as exported"),
    ("box .pk8 without stats", "box.pk8", pk8[:328], trade.swsh_check, True, "no battle stats"),
    (".pk9 given to Sword/Shield", "a.pk9", pk9, trade.swsh_check, False, "choose a .pk8"),
    (".pk9 renamed to .pk8", "renamed.pk8", entity_bytes("sv", pk9), trade.swsh_check, False, "received PK9"),
    ("damaged .pk8", "damaged.pk8", bytes(damaged), trade.swsh_check, False, "checksum"),
    ("cut-off .pk8", "short.pk8", pk8[:200], trade.swsh_check, False, "damaged"),
    ("illegal .pk8", "illegal.pk8", illegal, trade.swsh_check, False, "not legal"),
    ("good .pk9", "good.pk9", pk9, trade.check, True, "sent exactly as exported"),
    (".pk8 given to Scarlet", "b.pk8", pk8, trade.check, False, "original catch location"),
    (".pk8 renamed to .pk9", "renamed.pk9", pk8, trade.check, False, "received PK8"),
    ("damaged .pk9", "damaged.pk9", pk9[:200], trade.check, False, "cannot read"),
]
for what, name, data, check, accepted, words in CASES:
    (W / name).write_bytes(data)
    said = io.StringIO()
    with contextlib.redirect_stdout(said): result = check(W / name)
    verdict(result is accepted and words in said.getvalue() and (W / name).read_bytes() == data,
            f"launcher {'accepts' if accepted else 'refuses'} {what}", said.getvalue())
# A host writes the other side's Pokemon before the trade is confirmed: without "[done]" it must not count.
(trade.INCOMING / "swsh-cut.pk8").write_bytes(pk8)
(trade.LOGS / "swsh-cut.log").write_text("[sw] the joiner's Pokemon written\n")
said = io.StringIO()
with contextlib.redirect_stdout(said): code = trade.swsh_report("cut", trade.LOGS / "swsh-cut.log")
verdict(code == 1 and not list(trade.INCOMING.iterdir()) and (trade.BACKUPS / "unconfirmed-swsh-cut.pk8").exists(),
        "launcher does not count an interrupted Sword/Shield trade as received", said.getvalue())
sys.exit(failed)
