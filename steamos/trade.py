#!/usr/bin/env python3
"""Pokemon trades with a real Switch from this device. Run through ./pokeldn-trade.

  pokeldn-trade                     menu: choose the game first

Scarlet/Violet (.pk9), local wireless on this device's own Wi-Fi card:
  pokeldn-trade check FILE.pk9      offline validation, no radio, no root
  pokeldn-trade preflight           is everything in place for a live trade?
  pokeldn-trade live FILE.pk9       live trade: join the searching Switch (Wi-Fi goes offline until it ends)
  pokeldn-trade host FILE.pk9       live trade the other way round: the Switch joins us

Sword/Shield (.pk8), the game's LAN mode over your normal Wi-Fi (no root, no keys, Wi-Fi stays connected):
  pokeldn-trade swsh-check FILE.pk8 offline validation
  pokeldn-trade swsh-ready          is everything in place for a LAN trade?
  pokeldn-trade swsh FILE.pk8       trade: join the searching Switch
  pokeldn-trade swsh-host FILE.pk8  trade the other way round: the Switch joins us
"""
import getpass
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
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
    if path.suffix.lower() == ".pk8":
        bad("this is a Sword/Shield file (.pk8). Scarlet/Violet takes only .pk9, and it is not converted here: "
            "converting loses the original catch location. Use the Sword/Shield menu for it.")
        return False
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


def choose_file(ext="pk9", game="Scarlet/Violet"):
    """KDE's file picker, or a typed path."""
    if shutil.which("kdialog") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        out = subprocess.run(["kdialog", "--title", f"Choose the .{ext} to send", "--getopenfilename", str(OUTGOING),
                              f"{game} Pokemon (*.{ext} *.{ext.upper()})"], capture_output=True, text=True)
        return out.stdout.strip() or None
    return input(f"Path of the .{ext} (they live in {OUTGOING}): ").strip() or None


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


SV_ADVICE = "no Switch heard yet. Check that it says Searching, is offline, and is within a metre."


def follow(log, from_end=False, hint=False, alive=active, heard=HEARD, advice=SV_ADVICE):
    """Show the session's log until it ends; `hint` says so when no Switch has been heard for a while."""
    quiet_since = time.time()
    with open(log, errors="replace") as fh:
        if from_end:
            fh.seek(0, os.SEEK_END)
        while True:
            line = fh.readline()
            if line:
                print(line, end="", flush=True)
                if heard.search(line):
                    hint = False
                elif "[session]" in line:
                    quiet_since = time.time()
            elif hint and time.time() - quiet_since > 45:
                print(f"{Y}[launcher] Still listening: {advice}{N}", flush=True)
                quiet_since = time.time()
            elif alive():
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


# ---- Sword/Shield over the game's LAN mode: PokeLDN's own swsh-lan tools, run as the normal user ----

LAN_TOOLS = {"join": "swsh-lan", "host": "swsh-lan-host"}
LAN_SECONDS = 900
LAN_SCANS = 400         # searches of 1.5 s each, so about ten minutes to get the Switch searching
TRADED = re.compile(r"(?m)^\[done\] trade \d+ complete")
TRACKER = range(0x135, 0x13D)       # the PK8's HOME tracker


def swsh_args(offer, stamp, mode, capture=None):
    """The official app's own Sword/Shield LAN preset for `mode` (pokeldn/app/catalog.py), for our folders."""
    from pokeldn.app import catalog, command, settings
    tool = next(t for t in catalog.SWSH.tools if t.key == LAN_TOOLS[mode])
    profile = settings.Settings(keys=str(KEYS), received=str(INCOMING), capture=False)
    extra = {"--capture": str(capture)} if capture else {}
    args = command.build(tool, {"--offer-file": [{"file": str(offer), "source": "file"}]}, extra, profile, stamp)
    return tool.script, args + (["--scans", str(LAN_SCANS)] if mode == "join" else [])


def swsh_changes(raw, mode):
    """Every difference between the file and the record the LAN tool would offer, from that tool's own preparation."""
    from pokeldn import gen8
    from pokeldn.pokemon import prepare_offer
    from pokeldn.swsh import pokemon
    ours = gen8.load(raw)
    sent = gen8.load(prepare_offer("swsh", raw, transform=pokemon.build_from if mode == "join" else None))
    a, b = gen8.read(ours), gen8.read(sent)
    stored = len(raw) == gen8.SIZE_STORED       # no level or stats in the file: they are worked out, not changed
    changed = [f"{k} {a[k]!r} -> {b.get(k)!r}" for k in a if a[k] != b.get(k) and not (stored and k in ("level", "stats"))]
    if ours[TRACKER.start:TRACKER.stop] != sent[TRACKER.start:TRACKER.stop]:
        changed.append("HOME tracker")
    # Bytes no named field covers are counted too; 6 and 7 are the checksum.
    other = [i for i in range(gen8.SIZE_STORED if stored else gen8.SIZE_PARTY) if ours[i] != sent[i] and i not in (6, 7)]
    if other:
        changed.append(f"{len(other)} bytes differ in all, at {', '.join(f'{i:#x}' for i in other[:12])}"
                       + (" ..." if len(other) > 12 else ""))
    return changed, stored


def swsh_check(path, mode="join"):
    """PKHeX's verdict, a summary, and what the LAN tool would change. No network."""
    from pokeldn.pokemon import HOME_TRACKER_WARNINGS, SERVICE, BuilderError, summary
    path = Path(path).expanduser().resolve()
    print(f"\n{B}Offline check: {path.name}{N}")
    if path.suffix.lower() != ".pk8":
        bad("choose a .pk8 file (the Sword/Shield format)"
            + ("; .pk9 files go through the Scarlet/Violet menu" if path.suffix.lower() == ".pk9" else ""))
        return False
    try:
        raw = path.read_bytes()
        reply = SERVICE.check("swsh", str(path))
    except (OSError, ValueError, BuilderError) as exc:
        bad(f"cannot read this Pokemon (wrong or damaged file): {exc}")
        return False
    print(f"  {summary(reply)}\n  OT {reply['ot']} · ID {reply['trainer_id']:06d} · "
          f"{reply.get('encounter_place') or 'no catch location'} · IVs {'/'.join(map(str, reply['battle']['ivs']))}\n"
          f"  Moves: {', '.join(m for m in reply['moves'] if m)}")
    if not reply["legal"]:
        bad("PKHeX says this Pokemon is not legal, so it will not be sent:")
        print("        " + str(reply.get("problems") or reply.get("report")).replace("\n", "\n        "))
        return False
    ok("PKHeX legality check")
    if reply.get("home_tracker"):
        warn(f"{HOME_TRACKER_WARNINGS.get(reply['home_tracker'], reply['home_tracker'])}; it is left as it is")
    try:
        changed, stored = swsh_changes(raw, mode)
    except (ValueError, BuilderError) as exc:
        bad(f"the trade tool refused it: {exc}")
        return False
    if changed:
        warn("fields adjusted for the trade: " + ", ".join(changed))
    else:
        ok("the Pokemon is sent exactly as exported")
    if stored:
        warn("the file holds no battle stats (a box export); level and stats are worked out from its experience")
    if path.read_bytes() != raw:
        bad("the file changed while it was checked")
        return False
    return True


def wifi_connected():
    out = subprocess.run(["nmcli", "-t", "-f", "TYPE,STATE", "device"], capture_output=True, text=True).stdout
    return "wifi:connected" in out or "ethernet:connected" in out


def swsh_ready(mode="join"):
    print(f"\n{B}Is everything ready for a LAN trade?{N}  (no keys, no administrator rights)")
    import socket
    from pokeldn.ldn import pia_lan
    from pokeldn.pokemon import SERVICE, BuilderError
    good = True
    try:
        ok(f"PKHeX service answers ({len(SERVICE.species('swsh'))} species)")
    except BuilderError as exc:
        bad(f"PKHeX service: {exc}")
        good = False
    if active():
        bad("a Scarlet trade session has taken the Wi-Fi card; wait for it or use Restore Wi-Fi")
        good = False
    if wifi_connected():
        names = subprocess.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"],
                               capture_output=True, text=True).stdout.splitlines()
        names = [n.rsplit(":", 1)[0] for n in names if n.endswith(("-wireless", "-ethernet"))]
        ok(f"network connected: {', '.join(names)} (the Switch must be on this same network)")
    else:
        bad("this device is not connected to a network")
        good = False
    for port in (pia_lan.STATION_PORTS[0], *((pia_lan.BROWSE_PORT,) if mode == "host" else ())):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            try:
                probe.bind(("", port))
            except OSError:
                bad(f"UDP port {port} is in use; close any other PokeLDN window")
                good = False
    return good


LAN_STEPS = f"""
{B}On the Switch (Pokemon Sword or Shield){N}
  1. Put the Switch on the same Wi-Fi network as this device.
  2. In the game: X, Options, then press L + R + Left Stick (click it) together. The game says LAN mode is on.
  3. Y-Comm, Link Trade{{when}}. A Link Code is optional and ignored. Press A on both messages.
  4. When POKELDN appears, pick the Pokemon YOU GIVE and confirm. It arrives in PokemonTrades/Incoming.
  5. Trade ONCE. Picking again from the box would send the same Pokemon a second time.
  6. Let the animation and the save finish, then leave the trade screen with B.
"""


def swsh_live(path, mode="join", extra=()):
    """One LAN trade. `extra` arguments are for the offline self-test."""
    if not swsh_check(path, mode) or not swsh_ready(mode):
        print(f"\n{R}Not starting: fix the lines marked FAIL first.{N}")
        return 1
    path = Path(path).expanduser().resolve()
    print(LAN_STEPS.format(when="" if mode == "join" else " AFTER this window says it is up or waiting"))
    print("Your Wi-Fi stays connected the whole time.")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    staged = BACKUPS / f"sent-{stamp}-{re.sub(r'[^A-Za-z0-9._-]', '_', path.stem)}.pk8"
    shutil.copy2(path, staged)
    log = LOGS / f"swsh-{stamp}.log"
    script, args = swsh_args(staged, stamp, mode, LOGS / f"swsh-{stamp}.jsonl")
    # The tool keeps working copies of the offer in its data folder; this one goes when the trade ends, also when
    # the window is closed.
    signal.signal(signal.SIGHUP, lambda *_: sys.exit(129))
    with tempfile.TemporaryDirectory(prefix="pokeldn-swsh-") as data, open(log, "w") as out:
        child = subprocess.Popen([PYTHON, "-u", ROOT / script, *args, *extra], cwd=ROOT, stdin=subprocess.DEVNULL,
                                 stdout=out, stderr=subprocess.STDOUT,
                                 env={**os.environ, "POKELDN_DATA": data, "PYTHONDONTWRITEBYTECODE": "1"})
        print(f"{B}Running. Ctrl+C stops it; do not stop it once both sides have confirmed.{N}\n", flush=True)
        try:
            follow(log, alive=lambda: child.poll() is None, hint=mode == "join", heard=LAN_HEARD, advice=LAN_ADVICE)
        except KeyboardInterrupt:       # the tool got the same Ctrl+C and is closing its session
            print("\nStopping...")
        finally:
            try:
                child.wait(10)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                child.kill()
                child.wait()
    return swsh_report(stamp, log)


LAN_HEARD = re.compile(r"\[cx\] lan: session ")
LAN_ADVICE = "no Switch heard yet. Check that LAN mode is on, it says Searching, and it is on this same Wi-Fi network."


def swsh_report(stamp, log):
    """The tool's own "[done]" line is the proof of a trade: a host writes the other side's Pokemon before it."""
    from pokeldn.pokemon import SERVICE, BuilderError, summary
    done = len(TRADED.findall(log.read_text(errors="replace")))
    files = sorted(INCOMING.glob(f"swsh-{stamp}*.pk8"), key=lambda f: (len(f.name), f.name))
    got, unconfirmed = files[:done], files[done:]
    print(f"\n{B}Result{N}")
    for file in got:
        shutil.copy2(file, BACKUPS / f"received-{file.name}")
        try:
            print(f"  {G}Received{N} {summary(SERVICE.check('swsh', str(file)))}\n  {file}")
        except (BuilderError, OSError) as exc:
            print(f"  {Y}Received{N} {file} (PKHeX could not read it: {exc})")
    for file in unconfirmed:
        kept = BACKUPS / f"unconfirmed-{file.name}"
        file.rename(kept)
        warn(f"the trade stopped before it was confirmed; the Pokemon the Switch showed is kept apart: {kept}")
    if got:
        print("  The protocol finished. Now check the Switch: the Pokemon is in the box, the game saves, and it is still\n"
              "  there after closing and reopening the game. Then remove your original so it exists only once.\n"
              "  A finished trade does not show that Pokemon HOME will accept it.")
        if len(got) > 1:
            warn("more than one trade ran, so the same Pokemon was sent more than once; release the extra copies")
    elif done:
        bad("the trade finished but no received file was saved; see the log")
    else:
        print("  No completed trade was recorded. Check the Switch before sending the same Pokemon again.")
    print(f"  Log: {log}")
    (ok if wifi_connected() else bad)("network " + ("is" if wifi_connected() else "is not") + " connected")
    return 0 if got else 1


def swsh_menu():
    while True:
        print(f"\n{B}PokeLDN: Sword/Shield trade over LAN mode{N}   (.pk8, Wi-Fi stays connected)\n"
              "  1  Check a .pk8 (offline, safe)\n"
              "  2  Trade: join the searching Switch\n"
              "  3  Is everything ready?\n"
              "  4  Trade, host mode: the Switch joins us (a fallback)\n"
              "  5  Open the PokemonTrades folder\n"
              "  0  Back")
        pick = input("> ").strip()
        if pick in ("1", "2", "4"):
            file = choose_file("pk8", "Sword/Shield")
            if file:
                mode = "host" if pick == "4" else "join"
                swsh_check(file) if pick == "1" else swsh_live(file, mode)
        elif pick == "3":
            swsh_ready()
        elif pick == "5":
            subprocess.Popen(["xdg-open", TRADES], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif pick in ("0", "q", "quit"):
            return 0


def games():
    while True:
        print(f"\n{B}PokeLDN Trade: which game is on the Switch?{N}\n"
              "  1  Scarlet/Violet (.pk9), takes Wi-Fi offline during the trade\n"
              "  2  Sword/Shield (.pk8), LAN mode, Wi-Fi stays connected\n"
              "  0  Quit")
        pick = input("> ").strip()
        if pick == "1":
            menu()
        elif pick == "2":
            swsh_menu()
        elif pick in ("0", "q", "quit"):
            return 0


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
              "  0  Back")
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
    # Never inherited: an illegal Pokemon is never sent and a HOME tracker is never made up.
    os.environ.pop("POKELDN_ALLOW_ILLEGAL", None)
    os.environ["POKELDN_HOME_TRACKER"] = "empty"
    if not argv:
        return games()
    if argv[0] == "swsh-check" and len(argv) == 2:
        return 0 if swsh_check(argv[1]) else 1
    if argv[0] == "swsh-ready" and len(argv) == 1:
        return 0 if swsh_ready() else 1
    if argv[0] in ("swsh", "swsh-host") and len(argv) == 2:
        return swsh_live(argv[1], "join" if argv[0] == "swsh" else "host")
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
