#!/usr/bin/env python3
"""Scarlet/Violet local trades on this device's own Wi-Fi card. Run through ./pokeldn-trade.

  pokeldn-trade                     menu
  pokeldn-trade check FILE.pk9      offline validation, no radio, no root
  pokeldn-trade preflight           is everything in place for a live trade?
  pokeldn-trade live FILE.pk9       live trade: join the searching Switch (Wi-Fi goes offline until it ends)
  pokeldn-trade host FILE.pk9       live trade the other way round: the Switch joins us
"""
import getpass
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

HOME = Path.home()
TRADES = HOME / "PokemonTrades"
OUTGOING, INCOMING, BACKUPS, LOGS = (TRADES / n for n in ("Outgoing", "Incoming", "Backups", "Logs"))
KEYS = HOME / ".switch" / "prod.keys"
LOCAL = ROOT / "config" / "host.local.toml"
PYTHON = ROOT / ".venv" / "bin" / "python"
UNIT = "pokeldn-trade"
SECONDS = 900
LIMIT = {"join": 1800, "host": 900}      # the longest a session can last: scanning plus one seat
# (skip_encryption, accept_decrypted_ccmp). A is how this chip ran upstream before the flags existed.
PROFILES = {"A": (False, False, "software encryption (recommended for this Wi-Fi chip)"),
            "B": (True, False, "driver encryption (what other MediaTek mt76 cards use)"),
            "C": (True, True, "driver encryption + decrypted receive (Realtek style)")}
B, G, R, Y, N = ("\033[1m", "\033[32m", "\033[31m", "\033[33m", "\033[0m") if sys.stdout.isatty() else ("",) * 5


def ok(text): print(f"  {G}OK{N}    {text}")
def bad(text): print(f"  {R}FAIL{N}  {text}")
def warn(text): print(f"  {Y}NOTE{N}  {text}")


def sv_args(offer, stamp, capture=None, mode="host"):
    """The official app's own Scarlet/Violet preset for `mode` (pokeldn/app/catalog.py), for our folders."""
    from pokeldn.app import catalog, command, settings
    tool = next(t for t in catalog.SV.tools if t.key == f"sv-{mode}")
    profile = settings.Settings(keys=str(KEYS), received=str(INCOMING), capture=False)
    extra = {"--capture": str(capture)} if capture else {}
    if mode == "join":      # a console that hands us the host role is searched for again instead
        extra.update({"--seconds": str(SECONDS), "--no-take-host": True})
    return tool.script, command.build(tool, {"--trade-offer": [{"file": str(offer), "source": "file"}]},
                                      extra, profile, stamp)


def record_of(path):
    from pokeldn import gen9
    from pokeldn.pokemon import entity_bytes
    return gen9.load(entity_bytes("sv", Path(path).read_bytes()))


def check(path, mode="join"):
    """PKHeX's verdict, then the real trade launcher's own offer preparation with the radio left off."""
    from pokeldn import gen9
    from pokeldn.pokemon import SERVICE, BuilderError, summary
    path = Path(path).expanduser().resolve()
    print(f"\n{B}Offline check: {path.name}{N}")
    if path.suffix.lower() != ".pk9":
        bad("choose a .pk9 file (the Scarlet/Violet format)")
        return False
    try:
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        reply = SERVICE.check("sv", str(path))
    except (OSError, ValueError, BuilderError) as exc:
        bad(f"cannot read this Pokemon: {exc}")
        return False
    print(f"  {summary(reply)}")
    if not reply["legal"]:
        bad("PKHeX says this Pokemon is not legal, so it will not be sent:")
        print("        " + str(reply.get("problems") or reply.get("report")).replace("\n", "\n        "))
        return False
    ok("PKHeX legality check")
    stamp = f"check-{os.getpid()}"
    LOGS.mkdir(parents=True, exist_ok=True)
    dump = LOGS / f".{stamp}.hex"
    script, args = sv_args(path, stamp, mode=mode)
    try:
        run = subprocess.run([PYTHON, ROOT / script, *args, "--offer-dump", dump], cwd=ROOT, text=True,
                             capture_output=True, timeout=60)
        if run.returncode or not dump.exists():
            bad("the trade tool refused it:\n" + (run.stdout + run.stderr)[-1500:])
            return False
        ours, sent = record_of(path), gen9.from_wire(bytes.fromhex(dump.read_text().strip()))
    except subprocess.TimeoutExpired:
        bad("the trade tool did not answer within a minute")
        return False
    finally:
        dump.unlink(missing_ok=True)
    ok("the trade tool builds a valid 348-byte offer from it")
    a, b = gen9.read(ours), gen9.read(sent)
    changed = [k for k in a if a[k] != b.get(k)]
    if not changed:
        ok("the Pokemon is sent exactly as exported")
    else:
        warn("fields adjusted for the trade: " + ", ".join(f"{k} {a[k]!r} -> {b.get(k)!r}" for k in changed))
    if hashlib.sha256(path.read_bytes()).hexdigest() != before:
        bad("the file changed while it was checked")
        return False
    return True


def key_problem():
    """What is wrong with prod.keys, by entry name only; key values are never printed."""
    if not KEYS.is_file():
        return f"missing: put your own prod.keys at {KEYS}"
    from pokeldn.ldn import api
    try:
        from pokeldn import sv
        missing = api.missing_keys(api.load_keys(str(KEYS)), (sv.LDN_PROTOCOL,))
    except OSError as exc:
        return f"cannot be read ({exc.strerror})"
    return f"lacks {', '.join(missing)}" if missing else ""


def profile():
    host = tomllib.loads(LOCAL.read_text()).get("host", {}) if LOCAL.exists() else {}
    now = (host.get("skip_encryption", True), host.get("accept_decrypted_ccmp", True))
    return next((k for k, v in PROFILES.items() if v[:2] == now), "?")


def choose_profile():
    print(f"\n{B}Wi-Fi compatibility profile{N} (change only if the Switch sees the host but the trade never starts)")
    for key, (_, _, text) in PROFILES.items():
        print(f"  {key}  {text}{'   <- current' if key == profile() else ''}")
    pick = input("Profile (Enter keeps it): ").strip().upper()
    if pick in PROFILES:
        skip, accept, _ = PROFILES[pick]
        text = LOCAL.read_text()
        for name, value in (("skip_encryption", skip), ("accept_decrypted_ccmp", accept)):
            text = re.sub(rf"(?m)^{name}\s*=.*$", f"{name} = {str(value).lower()}", text)
        LOCAL.write_text(text)
        print(f"Using profile {profile()}.")


def preflight():
    print(f"\n{B}Is everything ready for a live trade?{N}")
    good = True
    problem = key_problem()
    if problem:
        bad(f"prod.keys {problem}")
        good = False
    else:
        ok("prod.keys has the entries a Scarlet/Violet trade needs")
    from pokeldn.pokemon import SERVICE, BuilderError
    try:
        ok(f"PKHeX service answers ({len(SERVICE.species('sv'))} species)")
    except BuilderError as exc:
        bad(f"PKHeX service: {exc}")
        good = False
    phys = [p for p in Path("/sys/class/ieee80211").glob("phy*")]
    modes = ""
    for phy in phys:
        modes = subprocess.run(["iw", "phy", phy.name, "info"], capture_output=True, text=True).stdout
        driver = (phy / "device" / "driver").resolve().name
        ready = all(re.search(rf"(?m)^\s+\* {m}$", modes) for m in ("AP", "monitor"))
        (ok if ready else bad)(f"Wi-Fi card {phy.name} ({driver}): access point and monitor modes")
        good &= ready
    if not phys:
        bad("no Wi-Fi card found")
        good = False
    missing = [t for t in ("iw", "ip", "nmcli", "sysctl", "systemd-run", "modprobe") if not shutil.which(t)]
    if missing or not os.path.exists("/dev/net/tun"):
        bad(f"missing system tools: {', '.join(missing) or '/dev/net/tun'}")
        good = False
    else:
        ok("system tools")
    if subprocess.run(["systemctl", "is-active", "--quiet", UNIT]).returncode == 0:
        bad("a trade session is already running; use Restore Wi-Fi")
        good = False
    key = profile()
    (ok if key in PROFILES else warn)(f"Wi-Fi compatibility profile {key}")
    return good


def choose_file():
    """KDE's file picker, or a typed path."""
    if shutil.which("kdialog") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        out = subprocess.run(["kdialog", "--title", "Choose the .pk9 to send", "--getopenfilename", str(OUTGOING),
                              "Scarlet/Violet Pokemon (*.pk9 *.PK9)"], capture_output=True, text=True)
        return out.stdout.strip() or None
    return input(f"Path of the .pk9 (they live in {OUTGOING}): ").strip() or None


def session_command(staged, stamp, log, token, mode):
    script, args = sv_args(staged, stamp, LOGS / f"sv-{stamp}.jsonl", mode)
    user = getpass.getuser()
    return ["systemd-run", f"--unit={UNIT}", "--collect", "--quiet",
            "--description=PokeLDN live trade (restores Wi-Fi when it ends)",
            "-p", f"ExecStopPost={HERE}/wifi-restore --auto",
            "-p", f"RuntimeMaxSec={LIMIT[mode] + 300}", "-p", "TimeoutStopSec=180", "-p", "KillMode=mixed",
            "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
            "-p", "RuntimeDirectory=pokeldn-data", "-p", f"WorkingDirectory={ROOT}",
            "--setenv=POKELDN_DATA=/run/pokeldn-data", "--setenv=PYTHONDONTWRITEBYTECODE=1",
            "--setenv=PYTHONUNBUFFERED=1", "--setenv=HOME=/run/pokeldn-data",
            str(HERE / "radio-session"), str(os.getpid()), str(token), user, str(LIMIT[mode] + 60),
            "--", str(PYTHON), "-u", str(ROOT / script), *args]


STEPS = {"join": f"""
{B}On the Switch (Pokemon Scarlet){N}
  1. Press X, open Poke Portal. The game must be OFFLINE (not connected to the internet).
  2. Choose Link Trade, set no Link Code, and choose Begin Searching. Hold the devices close together.
  3. This window finds the search and joins it. Refused joins while it is trying are normal.
     If the Switch stops searching, start the search again; leave this window running.
  4. When POKELDN appears, pick the Pokemon YOU GIVE. It arrives in PokemonTrades/Incoming.
  5. Confirm. Leave the trade screen with B only after the trade has been saved.
""", "host": f"""
{B}On the Switch (Pokemon Scarlet){N}
  1. Press X, open Poke Portal. The game must be OFFLINE (not connected to the internet).
  2. Choose Link Trade, no Link Code, and search AFTER this window says it is hosting.
  3. When POKELDN appears, pick the Pokemon YOU GIVE. It arrives in PokemonTrades/Incoming.
  4. Confirm. Leave the trade screen with B only after the trade has been saved.
"""}


def live(path, mode="join"):
    if not check(path, mode) or not preflight():
        print(f"\n{R}Not starting: fix the lines marked FAIL first.{N}")
        return 1
    path = Path(path).expanduser().resolve()
    print(STEPS[mode])
    print(f"{Y}Wi-Fi goes offline for this device until the trade ends (at most {LIMIT[mode] // 60} minutes).\n"
          f"Downloads, Remote Play and online tools stop. It reconnects by itself afterwards.{N}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    staged = BACKUPS / f"sent-{stamp}-{re.sub(r'[^A-Za-z0-9._-]', '_', path.stem)}.pk9"
    shutil.copy2(path, staged)
    log = LOGS / f"sv-{stamp}.log"
    log.touch()
    print("Administrator rights are needed to control the Wi-Fi card. Enter your own password if asked.")
    if subprocess.run(["sudo", "-v"]).returncode:
        print("No administrator rights; nothing was changed.")
        return 1
    token = subprocess.Popen(["sleep", "infinity"])
    stopped = False
    try:
        if subprocess.run(["sudo", *session_command(staged, stamp, log, token.pid, mode)]).returncode:
            print(f"{R}The session did not start; Wi-Fi was not touched.{N}")
            return 1
        print(f"{B}Running. Ctrl+C stops the trade and brings Wi-Fi back.{N}\n")
        follow(log, hint=mode == "join")
    except KeyboardInterrupt:
        stopped = True
    finally:
        token.kill()
        token.wait()
    if stopped:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        print("\nStopping and restoring Wi-Fi...")
        follow(log, from_end=True)
        signal.signal(signal.SIGINT, signal.default_int_handler)
    return report(stamp, log)


def active():
    state = subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", UNIT],
                           capture_output=True, text=True).stdout.strip()
    return state in ("active", "activating", "deactivating", "reloading")


HEARD = re.compile(r"\[sv\] (scan \d+:|joining|\*\*\* SEATED)")


def follow(log, from_end=False, hint=False):
    """Show the session's log until it ends; `hint` says so when no Switch has been heard for a while."""
    quiet_since = time.time()
    with open(log, errors="replace") as fh:
        if from_end:
            fh.seek(0, os.SEEK_END)
        while True:
            line = fh.readline()
            if line:
                print(line, end="", flush=True)
                if HEARD.search(line):
                    hint = False
                elif "[session]" in line:
                    quiet_since = time.time()
            elif hint and time.time() - quiet_since > 45:
                print(f"{Y}[launcher] Still listening: no Switch heard yet. Check that it says Searching, is offline, "
                      f"and is within a metre.{N}", flush=True)
                quiet_since = time.time()
            elif active():
                time.sleep(0.3)
            else:
                print(fh.read(), end="", flush=True)
                return


def report(stamp, log):
    got = sorted(INCOMING.glob(f"sv-{stamp}*.pk9"))
    print(f"\n{B}Result{N}")
    for file in got:
        shutil.copy2(file, BACKUPS / f"received-{file.name}")
        from pokeldn.pokemon import SERVICE, BuilderError, summary
        try:
            print(f"  {G}Received{N} {summary(SERVICE.check('sv', str(file)))}\n  {file}")
        except (BuilderError, OSError) as exc:
            print(f"  {Y}Received{N} {file} (PKHeX could not read it: {exc})")
    if got:
        print("  Your Pokemon is on the Switch. Remove the original from the Android save so it exists only once.")
    else:
        print("  No completed trade was recorded. Check the Switch before sending the same Pokemon again.")
    print(f"  Log: {log}")
    online = subprocess.run(["nmcli", "-t", "-f", "TYPE,STATE", "device"], capture_output=True, text=True).stdout
    if "wifi:connected" in online:
        ok("Wi-Fi is connected")
    else:
        bad("Wi-Fi is not connected: use Restore Wi-Fi, or restart the device")
    return 0 if got else 1


def menu():
    last = None
    while True:
        print(f"\n{B}PokeLDN: Scarlet/Violet local trade{N}   (Wi-Fi profile {profile()})\n"
              "  1  Check a .pk9 (offline, safe)\n"
              "  2  Live trade: join the searching Switch (takes Wi-Fi offline)\n"
              "  3  Is everything ready?\n"
              "  4  Wi-Fi compatibility profile\n"
              "  5  Restore Wi-Fi now\n"
              "  6  Open the PokemonTrades folder\n"
              "  7  Live trade, host mode (did not reach the Switch on 31 Dec; a fallback)\n"
              "  0  Quit")
        pick = input("> ").strip()
        if pick in ("1", "2", "7"):
            last = choose_file()
            if last:
                check(last) if pick == "1" else live(last, "join" if pick == "2" else "host")
        elif pick == "3":
            preflight()
        elif pick == "4":
            choose_profile()
        elif pick == "5":
            subprocess.run([HERE / "wifi-restore"])
        elif pick == "6":
            subprocess.Popen(["xdg-open", TRADES], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif pick in ("0", "q", "quit"):
            return 0


def main(argv):
    if os.geteuid() == 0:
        print("Run this as your normal user; it asks for administrator rights only for a live trade.")
        return 2
    for folder in (OUTGOING, INCOMING, BACKUPS, LOGS):
        folder.mkdir(parents=True, exist_ok=True)
    if not argv:
        return menu()
    if argv[0] == "check" and len(argv) == 2:
        return 0 if check(argv[1]) else 1
    if argv[0] == "preflight" and len(argv) == 1:
        return 0 if preflight() else 1
    if argv[0] in ("live", "host") and len(argv) == 2:
        return live(argv[1], "join" if argv[0] == "live" else "host")
    print(__doc__)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(130)
