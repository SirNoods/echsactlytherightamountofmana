# Changelog

Versions follow [semantic versioning](https://semver.org). The Release workflow adds new sections
from the commit messages.

## 0.1.0-beta.3 (2027-01-01)

Everyone needs this version, and so does the server. Servers now speak WebSocket, so a reverse
proxy such as Caddy can sit in front.

### Added

- The game runs in the browser: the server hands it out, and nobody has to install anything
- Lobbies with a link to share. A server can run several at once, and desktop players can join the
  same ones
- The lobby has a host: only they can change the house rules and start, and everyone sees the rules
- An optional password for opening lobbies, also in the NixOS module (passwordFile)
- A switch for the bright spell flashes, on the title screen and at the table
- Your game reconnects by itself when the connection drops in a match
- The table says when it is waiting for someone who dropped out, and asks before removing them
- A clear message when your game and the server are different versions
- Nicknames can have 24 letters instead of 12. Long ones shrink to fit

### Fixed

- A connection that died silently, such as lost Wi-Fi, could lock you out of your own match
- If everybody dropped out at once, the match was lost. It now waits 5 minutes
- Empty tick boxes were almost invisible
- The small log hid the newest line when the lines before it were long
- Animations in the lobby stopped when someone left it

### Changed

- The Port box is gone. Put the port behind the address, as in 192.168.1.20:7777, or paste a link

## 0.1.0-beta.2 (2027-01-01)

### Changed

- Rename the game to Echsactlytherightamountofmana, with a lizard for the Echs on the title screen
- Downloads, the Nix package, its commands and the NixOS service now carry the new name (services.echsactlytherightamountofmana)

## 0.1.0-beta.1 (2027-01-01)

The first public beta.

### Added

- Online matches for 2 to 8 wizards, with teams, a shared mana pool and rejoining after a disconnect
- All 57 cards, 153 in the deck, each with its own pixel art
- A round oak table, animated spells, sound effects and a lizard that runs across it now and then
- A wizard designer with hats, familiars and player colours
- Windows, Linux and AppImage builds, and a Nix flake with a NixOS module for the server
