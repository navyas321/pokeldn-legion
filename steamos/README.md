# PokeLDN on this Legion Go S (MT7922, native Wi-Fi)

Everything here lives in the home folder; no SteamOS system file is changed. Git ignores this folder.

| path | what |
|---|---|
| `~/pokeldn` | PokeLDN source, `.venv` (Python 3.13), PKHeX service in `services/pkhex/bin` |
| `~/pokeldn/steamos/pokeldn-trade` | launcher (menu, or `check` / `preflight` / `live` / `host`, and `swsh...` below) |
| `~/pokeldn/steamos/wifi-restore` | Wi-Fi recovery |
| `~/pokeldn/steamos/radio-session` | root side of a live Scarlet trade, used by the launcher |
| `~/pokeldn/config/host.local.toml` | Wi-Fi profile for this chip |
| `~/.local/share/pokeldn-toolchain` | uv, Python 3.13, .NET 10 SDK |
| `~/PokemonTrades` | Outgoing, Incoming, Backups, Logs |
| `~/.switch/prod.keys` | your own keys (you supply this) |

Install keys: `~/pokeldn/scripts/install_switch_keys.sh --source /full/path/to/prod.keys`

## What a live Scarlet trade changes, all temporary
NetworkManager releases wlan0; iwd is stopped and masked in `/run`; PokeLDN's interfaces are
marked unmanaged in `/run`; `ldn-tap` joins firewalld's trusted zone at runtime; two rp_filter values
change. `wifi-restore` undoes all of it, and a restart clears all of it.
Logs and `.jsonl` captures in `Logs` can contain trainer names and MAC addresses.

## Which mode (Scarlet/Violet)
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

## Sword/Shield (`.pk8`), LAN mode
In the launcher choose Sword/Shield, or use `swsh-check` / `swsh-ready` / `swsh` / `swsh-host` with a `.pk8`.
No Wi-Fi takeover, no root, no keys: Wi-Fi stays connected. It runs PokeLDN's own `swsh-lan` and `swsh-lan-host` tools.
Works with a real Switch (Jan 2027).

1. Put the Switch on the same Wi-Fi network as this device (a guest network that separates devices will not work).
2. In the game: X, Options, press L + R + Left Stick together. The game says LAN mode is on.
3. Y-Comm, Link Trade (a Link Code is ignored), A on both messages. Menu 2 finds the search within about 10 minutes.
4. When POKELDN appears, choose the Pokemon to give and confirm. Trade once: picking again sends the same Pokemon again.
5. Let the animation and save finish, then leave with B.

Before anything is sent, PKHeX checks the file and the launcher lists every field that would change. Illegal, damaged and
`.pk9` files are refused; Scarlet refuses `.pk8`, because converting loses the original catch location. A HOME tracker is
never made up. Files go to Incoming, Backups and Logs as `swsh-*`. A trade counts only once the tool reports it complete;
a Pokemon from a trade that stopped earlier is kept in Backups as `unconfirmed-*`. A finished trade does not show that
Pokemon HOME will accept the Pokemon.

Host mode (menu 4, the Switch joins us) is the fallback. SteamOS's firewall already allows the ports (UDP 1024 and up).
Upstream tested LAN mode with a retail Sword on a Switch 2.
Local wireless (`bin/swsh_host.py`) needs keys, root and the same Wi-Fi takeover as Scarlet; the launcher does not offer it.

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
also keeps working files in `~/.local/share/pokeldn` and, after running its tools by hand, `~/Documents/pokeldn`.
