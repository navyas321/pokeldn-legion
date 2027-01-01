# PokeLDN on this Legion Go S (MT7922, native Wi-Fi)

Everything here lives in the home folder; no SteamOS system file is changed. Git ignores this folder.

| path | what |
|---|---|
| `~/pokeldn` | PokeLDN source, `.venv` (Python 3.13), PKHeX service in `services/pkhex/bin` |
| `~/pokeldn/steamos/pokeldn-trade` | launcher (menu, or `check` / `preflight` / `live` / `host`) |
| `~/pokeldn/steamos/wifi-restore` | Wi-Fi recovery |
| `~/pokeldn/steamos/radio-session` | root side of a live trade, used by the launcher |
| `~/pokeldn/config/host.local.toml` | Wi-Fi profile for this chip |
| `~/.local/share/pokeldn-toolchain` | uv, Python 3.13, .NET 10 SDK |
| `~/PokemonTrades` | Outgoing, Incoming, Backups, Logs |
| `~/.switch/prod.keys` | your own keys (you supply this) |

Install keys: `~/pokeldn/scripts/install_switch_keys.sh --source /full/path/to/prod.keys`

## What a live trade changes, all temporary
NetworkManager releases wlan0; iwd is stopped and masked in `/run`; PokeLDN's interfaces are
marked unmanaged in `/run`; `ldn-tap` joins firewalld's trusted zone at runtime; two rp_filter values
change. `wifi-restore` undoes all of it, and a restart clears all of it.
Logs and `.jsonl` captures in `Logs` can contain trainer names and MAC addresses.

## Which mode
Menu 2 / `live` joins the Switch's own search (start searching on the Switch). Menu 7 / `host` waits for the
Switch to join us; on 31 Dec 2026 it ran for 5 minutes and nothing from the Switch arrived.

## Wi-Fi does not come back
After every trade the Wi-Fi driver is reloaded, because on 31 Dec the card stalled minutes after a session while
still showing "connected". Restore now checks that the router answers, and reloads the driver if it does not.
1. Desktop: "Restore Wi-Fi (PokeLDN)". 2. Otherwise restart the device (hold power if it hangs).

## Update
    cd ~/pokeldn && git pull
    .venv/bin/python -m pip install -r requirements.txt
    ~/.local/share/pokeldn-toolchain/dotnet/dotnet build -c Release services/pkhex

## Pokemon Shield (separate; the launcher does not cover it)
Uses `.pk8`. Supported by PokeLDN in two ways:
- LAN mode, preferred: no Wi-Fi takeover, no root, no keys. Switch and this device on the same Wi-Fi.
  In Shield's Options press L + R + Left Stick; then Y-Comm, Link Trade. While it searches:

      cd ~/pokeldn && .venv/bin/python -m pokeldn swsh-lan -- --offer-file /full/path/mon.pk8

  Received files go to `~/Documents/pokeldn/Received`. SteamOS's firewall already allows the ports it uses (UDP 1024 and up).
  Upstream tested this with a retail Sword on Switch 2 and an emulated Shield, not a retail Shield.
- Local wireless: `bin/swsh_host.py`; needs keys, root and the same Wi-Fi takeover as Scarlet.

## Pokemon Legends Z-A (separate; the launcher does not cover it)
Uses `.pa9`. Local wireless only: `bin/za_host.py` needs prod.keys (same entries as Scarlet), root and the
same Wi-Fi takeover. Console: X, Link Play, Link Trade, Nearby Players, code 00000000.
Run it only through `radio-session` or with `wifi-restore` afterwards, because it does not restore Wi-Fi itself.
Needs a console where Z-A trading is unlocked. Untested on this Wi-Fi chip.

## Uninstall
Run Restore Wi-Fi first if a trade was interrupted, then:

    rm -rf ~/pokeldn ~/.local/share/pokeldn-toolchain
    rm -f ~/Desktop/pokeldn-*.desktop ~/.local/share/applications/pokeldn-*.desktop

`~/PokemonTrades` and `~/.switch` hold your own files; delete them only if you want to. PokeLDN
also keeps working files in `~/.local/share/pokeldn` and, after Shield runs, `~/Documents/pokeldn`.
