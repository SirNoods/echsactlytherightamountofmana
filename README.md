# <img src=".github/logo.png" alt="Echsactlytherightamountofmana" width="640">

That reads Echsactlytherightamountofmana. "Echsen" is German for lizards.

A small wizard card game for 2 to 8 friends. Godot client, Python server.

## Play

If a friend sent you a link to a lobby, open it: the game runs in the browser, on a computer with
a keyboard and mouse. There is also a desktop version, which joins the same lobbies: paste the
link into its Server box.

Get the newest desktop version from
[Releases](https://github.com/SirNoods/echsactlytherightamountofmana/releases):

- **Windows:** unzip the `windows.zip` and run the exe. It is not signed, so Windows may warn
  about it: More info > Run anyway.
- **Linux:** mark the `.AppImage` as executable and run it. The `linux.tar.gz` holds the plain
  binary if you prefer that.
- **NixOS:** use the flake, see below. The AppImage and the plain binary won't start there
  without extra setup.

The desktop version has to match the server's. Browsers always get the right one.

## Host

One person runs the server. It only needs Python 3.11+: unzip `server.zip` from the release and
run `python3 server.py`. It serves the browser version and the matches on one port, 7777.

1. Open the server's address in a browser, such as `http://192.168.1.20:7777` on your own network,
   or enter it in the desktop version. Press "Open a lobby".
2. Press "Copy the link for your friends" and send it to them. Whoever opens it is in your lobby.

Each lobby has its own link, and up to 50 can run side by side. Whoever has been in a lobby longest
is its host: only they can change the house rules and start the match. If they leave, the next one
takes over. An empty lobby closes after 5 minutes.

### Over the internet

Put a reverse proxy with HTTPS in front. With [Caddy](https://caddyserver.com) this is all it
takes, and it gets the certificate by itself:

    game.example.com {
        reverse_proxy 127.0.0.1:7777
    }

Start the server with `--host 127.0.0.1` then, so that it can only be reached through Caddy.

To keep strangers from using your server, put a password in a text file:

    python3 server.py --password-file password.txt

It is only needed to open a lobby. The links hold a random code and let your friends in without it,
so send them to nobody else. The server never lists its lobbies and asks search engines to stay
away, but the names of HTTPS sites are public, so somebody may still find the title screen.
Each player's game remembers the password in plain text, so don't reuse an important one.

### Leave it running on a Linux server

With `server.zip` unzipped to `/opt/wizards` and the password in `/etc/wizards-password`
(`chmod 600` is fine), save this as `/etc/systemd/system/wizards.service`:

    [Unit]
    Description=Echsactlytherightamountofmana server
    After=network.target

    [Service]
    ExecStart=/usr/bin/python3 /opt/wizards/server.py --password-file %d/password
    LoadCredential=password:/etc/wizards-password
    DynamicUser=yes
    Restart=on-failure

    [Install]
    WantedBy=multi-user.target

Then run `sudo systemctl enable --now wizards`. It starts again after a reboot. This needs
systemd 250 or newer, so Ubuntu 24.04 or Debian 12. After an update of the files or the password,
run `sudo systemctl restart wizards`.

## Nix

Try it without installing anything:

    nix run github:SirNoods/echsactlytherightamountofmana            # the game
    nix run github:SirNoods/echsactlytherightamountofmana#server     # the server, port 7777

Or add it to the flake of your own hosts:

    inputs.echsactlytherightamountofmana = {
      url = "github:SirNoods/echsactlytherightamountofmana";
      inputs.nixpkgs.follows = "nixpkgs";    # optional, needs Godot 4.3+
    };

Add `/v0.1.0-beta.1` to the end of the url to stay on one release. Then, in the modules of a host
(with `inputs` passed in through `specialArgs`):

    { inputs, pkgs, ... }: {
      # The game, on a PC you play on. The command is echsactlytherightamountofmana.
      environment.systemPackages =
        [ inputs.echsactlytherightamountofmana.packages.${pkgs.stdenv.hostPlatform.system}.client ];

      # The server, on the host that should run it.
      imports = [ inputs.echsactlytherightamountofmana.nixosModules.default ];
      services.echsactlytherightamountofmana = {
        enable = true;
        openFirewall = true;    # port 7777, change it with "port"
        # Optional. A string, not a path, or the password ends up in the Nix store.
        passwordFile = "/var/lib/secrets/wizard-password";
      };
    }

Behind Caddy on the same host, leave `openFirewall` out and use this instead:

      services.echsactlytherightamountofmana = {
        enable = true;
        address = "127.0.0.1";
        passwordFile = "/var/lib/secrets/wizard-password";
      };
      services.caddy.virtualHosts."game.example.com".extraConfig = "reverse_proxy 127.0.0.1:7777";

`overlays.default` adds the same packages as `pkgs.echsactlytherightamountofmana` and
`pkgs.echsactlytherightamountofmana-server`.
On other distros with Nix installed the client may crash at startup because it cannot find your
graphics driver. Use the AppImage there instead.

## Work on it

    nix develop                    # Godot and Python, or install them yourself
    python server/server.py        # add --web build/web for the browser version, after a build
    godot4 --path client           # or open client/project.godot in the editor and press F5
    tools/build.sh                 # all the release files, into dist/

Every push to main and every pull request runs the server tests, builds the game and checks the
flake.

## Release a new version

On GitHub, open Actions > Release > Run workflow and type the new version. It tests and builds
everything, sets the version, writes CHANGELOG.md from the commit messages, tags it and publishes
the downloads. Versions with a dash, like `0.2.0-beta.1`, are marked as pre-releases.

- Start a commit message with `feat:` to list it under Added, or `fix:` for Fixed. Anything else
  goes under Changed, except `chore:`, `ci:`, `docs:`, `test:`, `build:`, `refactor:` and
  `style:`, which are left out.
- While the game is at 0.x: raise the middle number when the server and everyone's game have to be
  updated together (0.1.0 to 0.2.0), and the last one for changes that still work with the older
  version (0.1.0 to 0.1.1).

Each release is then announced on Discord, if the repository has a secret named `DISCORD_WEBHOOK`
with the URL of a channel's webhook. Without it, or if Discord is down, the release still goes out.
Actions > Announce on Discord posts a release again.

## Rules as implemented

- Tap out (the button) is the Too Much Mana knockout.
- The table shares a pool of 70 mana, whatever the player count. The lobby can raise it.
- Discarded cards go to a hidden pile. It is shuffled into a new draw pile only when the
  draw pile is empty and someone has to draw.
- Spent and lost mana goes back to the supply (can be turned off in the lobby).
- A mana debt blocks the turn until it is drunk off or taken as damage.
- Only wizards who hold a reaction they could use are asked to react, counting mana they
  could still drink. If nobody does, the spell lands at once. The target of a damage spell
  has all the time they need, others get 10 seconds (the host can change it in the lobby).
- Heal and Greater Heal take effect at once, nobody is asked.
- For a curse, only wizards it can hit are asked.
- If someone's connection drops, their game tries to get back in by itself. After a crash or a
  restart they can rejoin with the same name from the same PC. Until then the match waits when it
  is their move, or anyone can click their panel to remove them for good.
- If everybody drops out, the lobby and its match are kept for 5 minutes.

Where the card list left room, the game does this:

- Shields stop damage only. Ice Bolt still makes you discard if you block it.
- Magic Shield, Mirror Shield and Frozen Bunny each protect one wizard, you or another.
- Curses are not spells: shields and Force Field don't stop them, but Runic Armor,
  Magic Cap and Annihilation do.
- Passing on Lightning costs the extra Lightning card but no mana.
- With two players left, the neighbour of your target is you.
- Curse of Vigour skips its caster. Curse of Even and Odd do not.
- If several wizards tie for the lowest mana, Warp Discharge hits all of them.
- When you must discard, you choose the card. Icy Grasp steals at random.
- Magic Capture skips Events in the discard pile.
- Elixir Transmutation allows one trade per wizard each time it is drawn.
- Annihilation can hit the spell being cast, artefacts, lasting spells, rules and the
  current Event, but not another defensive card.
- Curse of Rules is judged by you: click the rule, then whoever broke it.
- Potent Elixir doubles one sip ("sips" in cards.json).

Birthdays are only used for the age and birth month curses. The server never shows
them to other players.

## Controls

You sit at the bottom of the table and the others follow clockwise from your left.
A line above your hand says what to do when it is up to you. The button above the potion moves the
game on: End turn, Pass, Take it or Cancel. Cards that glow can be played now, and a card that
only lacks mana says how much. Fire cards are red, ice blue and electric yellow.
Point at a card in your hand to raise it. The crystals in the middle are the mana pool:
a small one is 1 mana, a large purple one 50. Click the log in the corner to enlarge it.
Hover a card or a small icon to read its full text. Click a glowing Glove or Mirror
icon to use it. Mouse for everything, plus Space to drink and Escape to cancel a spell.
F11 toggles fullscreen (sharpest at 720p, 1440p and 4K).
The speaker button mutes the sound on your own PC, and the lightning button turns off the
bright flashes of spells (also on the title screen).

## Your wizard

"Design wizard" on the title screen or in the lobby opens the designer. Your look
is saved on your PC and shown to everyone. Your colour marks your name and frame at the
table. Two wizards may wear the same one, but the lobby warns about it. New hats, pets and so on are extra
columns in client/assets/wizard_parts.png (one row per part, 64x64 cells); then
add a name for it to that part's list in OPTIONS at the top of
client/scripts/wizard.gd. Keep the names in the same order as the columns.

## Changing cards

Edit server/cards.json and restart the server. Costs, amounts, copies and texts can be
changed freely, and properties can be combined. "text" is the short text on the card,
"full" the tooltip. Properties:

- Spells: damage, splash (neighbours), recoil (caster), lose_mana, discard_cards, heal,
  heal_self, steal (random or pick), freeze, blind, field, swap, redraw, sips, chain.
- target: any, other, two, others, all, self.
- Defensive: prevent, redirect, last_wish, capture, annihilate.
- Artefacts: resist, boost, hand_limit, unique, cap, curse_proof, wild, glove, peek.
- Events: storm, hand_limit, leak, focus, heal, visit, warp, transmute.
- discard: the cards to burn: fire, ice, electric, curse, supporting, defensive.

Art is matched by card id in client/assets. `tools/make_assets.py` (needs Pillow and numpy)
redraws all the art and `tools/make_sounds.py` rebuilds the sound effects.

## Credits

Font: Jersey 15 by the Soft Type Project Authors, SIL Open Font License
(client/assets/jersey15-LICENSE.txt), resized slightly to fit the pixel grid.

## Tests

    cd server && python -m unittest
