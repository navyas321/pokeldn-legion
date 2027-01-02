# PokeLDN on a Legion Go S (SteamOS)

Everything needed to recreate this setup: Pokemon trades with a retail Switch over the handheld's own
Wi-Fi card (MediaTek MT7922), no ESP32 board. Built on [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn)
(GPL, see its LICENSE inside `upstream/`).

## Recreate it
    ./install.sh                     # about 2 GB of free space, no root
    ~/pokeldn/scripts/install_switch_keys.sh --source /path/to/your/prod.keys
    ./selftest.py                    # offline trades and file checks for both games, Wi-Fi stays on
    ~/pokeldn/steamos/pokeldn-trade preflight

Then open **PokeLDN Trade** on the desktop. Steps for both games, in both directions: [TRADING.md](TRADING.md). If GitHub no longer has the upstream project, run
`./install.sh --offline-source`. Keys, Pokemon, saves and trade logs are deliberately not in this repo.

## Status
| | offline two-way trade | real Switch |
|---|---|---|
| Scarlet/Violet | works | works: join mode (menu 2), Wi-Fi profile A, 31 Dec 2026 |
| Sword/Shield, LAN mode (launcher, `.pk8`) | works, both roles | works, Jan 2027 |
| Sword/Shield, local wireless | protocol works over loopback | not tried |

Scarlet host mode (menu 7) got nothing from the Switch on 31 Dec. The launcher asks for the game first:
Scarlet/Violet takes `.pk9` over local wireless (Wi-Fi goes offline during the trade), Sword/Shield takes `.pk8` over
the game's LAN mode (Wi-Fi stays connected, no root, no keys). Files are never converted between the two.
An offline pass does not prove a real Switch trade, and a real trade does not prove Pokemon HOME will accept the Pokemon.

## Contents
- [TRADING.md](TRADING.md) how to trade, step by step
- `steamos/` launcher, root-side session script, Wi-Fi restore; details in [steamos/README.md](steamos/README.md)
- `config/host.local.toml.in` Wi-Fi profile (software encryption) for the MT7922
- `desktop/` shortcuts; `constraints.txt` tested Python package versions
- `upstream/` source copy of PokeLDN at the tested commit `dcdcfe2c`
- `install.sh`, `selftest.py`
