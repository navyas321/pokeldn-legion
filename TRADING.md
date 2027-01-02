# How to trade

Every trade is a swap: the Switch gets the file you pick, and you get the Pokemon you choose on the Switch.
Both directions use the same steps; only what you put on each side differs.

| | Scarlet/Violet (Gen 9) | Sword/Shield (Gen 8) |
|---|---|---|
| File | `.pk9` | `.pk8` |
| Connection | local wireless | the game's LAN mode |
| Wi-Fi on this device | offline during the trade, then reconnects | stays connected |
| Needs | `prod.keys`, your administrator password | the Switch on the same Wi-Fi network |
| Launcher | `1`, then `2` | `2`, then `2` |

Files cannot be swapped between the two games: each takes only its own format.

## Which direction?

**This device to the Switch** (a Pokemon from another save)
1. In PKForge, open the save, select the Pokemon, and choose Export, then Export .pk file. Scarlet/Violet gives a
   `.pk9`, Sword/Shield a `.pk8`.
2. Copy the file from the Android device to `~/PokemonTrades/Outgoing` on this device.
3. Trade it with the steps below. On the Switch, give a Pokemon you do not need.
4. Once it is on the Switch and saved, remove the original from the other save so it exists only once.

**The Switch to this device** (a Pokemon from the Switch)
1. Put a file of a Pokemon you do not need in `~/PokemonTrades/Outgoing`. The Switch receives it.
2. Trade with the steps below. On the Switch, give the Pokemon you want to move.
3. It arrives in `~/PokemonTrades/Incoming`, with a second copy in `Backups`.
4. Copy the file to the Android device. In PKForge, back up and open the other save, go to a box with an empty slot,
   choose Import .pk files, and save.

## Scarlet/Violet (`.pk9`)
1. On the Switch: press X and open Poke Portal. Stay offline (not connected to the internet).
2. Choose Link Trade, set no Link Code, and choose Begin Searching. Keep the two devices within a metre.
3. On this device: open **PokeLDN Trade**, choose `1`, then `2`, and pick the `.pk9`. Enter your password if asked.
4. Wait for it to find the Switch. Refused joins while it tries are normal. If the Switch stops searching, start the
   search again and leave the launcher running.
5. When POKELDN appears, pick the Pokemon you give and confirm.
6. Wait until the game has saved, then leave with B. Wi-Fi reconnects by itself; if not, open **Restore Wi-Fi (PokeLDN)**.

## Sword/Shield (`.pk8`)
1. Put the Switch on the same Wi-Fi network as this device. A guest network that separates devices will not work.
2. In the game: press X, open Options, and press L + R + Left Stick together. The game says LAN mode is on.
3. Y-Comm, Link Trade, and press A on both messages. A Link Code is ignored.
4. On this device: open **PokeLDN Trade**, choose `2`, then `2`, and pick the `.pk8`. It searches for about 10 minutes.
5. When POKELDN appears, pick the Pokemon you give and confirm. Trade once: picking again sends the same file again.
6. Wait for the animation and the save, then leave with B.

If the Switch is never found, try host mode: choose `2`, then `4`, and start the Switch's search after the launcher says
it is up or waiting.

## Good to know
- The launcher checks that the Pokemon is legal first and refuses illegal, damaged or wrong-format files.
- Do not press Ctrl+C or close the window once both sides have confirmed.
- After a trade, close and reopen the game to check that the Pokemon is still there.
- If no completed trade is recorded, check the Switch before sending the same Pokemon again.
- A finished trade does not show that Pokemon HOME will accept the Pokemon.
- From a terminal: `~/pokeldn/steamos/pokeldn-trade live FILE.pk9` or `~/pokeldn/steamos/pokeldn-trade swsh FILE.pk8`.
