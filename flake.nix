{
  description = "Too Much Mana: a wizard card game";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      forAll = f: lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (s: f nixpkgs.legacyPackages.${s});
      # project.godot is the one place the version is written down.
      version = builtins.head (builtins.match ''.*config/version="([^"]*)".*''
        (builtins.readFile ./client/project.godot));

      packagesFor = pkgs: rec {
        server = pkgs.writeShellApplication {
          name = "tmm-server";
          text = ''exec ${pkgs.python3}/bin/python3 ${./server}/server.py "$@"'';
        };
        # The game data is built once, so launching is quick and several clients can run at once.
        data = pkgs.runCommand "too-much-mana-${version}.pck" { nativeBuildInputs = [ pkgs.godot_4 ]; } ''
          export HOME=$TMPDIR
          cp -r ${./client} client; chmod -R u+w client
          godot4 --headless --path client --import
          godot4 --headless --path client --export-pack Linux "$PWD/game.pck"
          cp game.pck $out
        '';
        client = pkgs.runCommand "too-much-mana-${version}" {
          inherit version;
          nativeBuildInputs = [ pkgs.makeWrapper ];
          meta.mainProgram = "tmm-client";
        } ''
          makeWrapper ${pkgs.godot_4}/bin/godot4 $out/bin/tmm-client --add-flags "--main-pack ${data}"
          install -Dm644 ${./client/icon.png} $out/share/icons/hicolor/256x256/apps/too-much-mana.png
          install -Dm644 ${./packaging/too-much-mana.desktop} $out/share/applications/too-much-mana.desktop
          substituteInPlace $out/share/applications/too-much-mana.desktop --replace-fail Exec=too-much-mana Exec=tmm-client
        '';
        default = client;
      };
    in {
      packages = forAll packagesFor;

      overlays.default = final: _: {
        too-much-mana = (packagesFor final).client;
        too-much-mana-server = (packagesFor final).server;
      };

      nixosModules.default = import ./packaging/module.nix self;

      checks = forAll (pkgs: {
        inherit (self.packages.${pkgs.stdenv.hostPlatform.system}) client;
        tests = pkgs.runCommand "too-much-mana-tests" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          cp ${./server}/* .
          python3 -m unittest
          touch $out
        '';
        # Builds the systemd unit that services.too-much-mana.enable produces.
        module = (lib.nixosSystem {
          modules = [
            self.nixosModules.default
            {
              nixpkgs.hostPlatform = pkgs.stdenv.hostPlatform.system;
              system.stateVersion = lib.trivial.release;
              services.too-much-mana = { enable = true; openFirewall = true; };
            }
          ];
        }).config.systemd.units."too-much-mana.service".unit;
      });

      devShells = forAll (pkgs: {
        default = pkgs.mkShell { packages = [ pkgs.godot_4 pkgs.python3 ]; };
      });
    };
}
