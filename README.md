# PokeLDN on a Legion Go S (SteamOS)

Everything needed to recreate this setup: Pokemon trades with a retail Switch over the handheld's own
Wi-Fi card (MediaTek MT7922), no ESP32 board. Built on [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn)
(GPL, see its LICENSE inside `upstream/`).

## Recreate it
    ./install.sh                     # about 2 GB of free space, no root
    ~/pokeldn/scripts/install_switch_keys.sh --source /path/to/your/prod.keys
    ./selftest.py                    # offline trades, Wi-Fi stays on
    ~/pokeldn/steamos/pokeldn-trade preflight

Then open **PokeLDN Trade** on the desktop. If GitHub no longer has the upstream project, run
`./install.sh --offline-source`. Keys, Pokemon, saves and trade logs are deliberately not in this repo.

## Status
| | offline two-way trade | real Switch |
|---|---|---|
| Scarlet/Violet | works | works: join mode (menu 2), Wi-Fi profile A, 31 Dec 2026 |
| Sword/Shield, LAN mode | works | not tried |
| Sword/Shield, local wireless | protocol works over loopback | not tried |

Host mode (menu 7) got nothing from the Switch on 31 Dec. The launcher covers Scarlet/Violet only.

## Contents
- `steamos/` launcher, root-side session script, Wi-Fi restore; details in [steamos/README.md](steamos/README.md)
- `config/host.local.toml.in` Wi-Fi profile (software encryption) for the MT7922
- `desktop/` shortcuts; `constraints.txt` tested Python package versions
- `upstream/` source copy of PokeLDN at the tested commit `dcdcfe2c`
- `install.sh`, `selftest.py`
