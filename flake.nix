{
  description = "Echsactlytherightamountofmana: a wizard card game";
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
          name = "echsactlytherightamountofmana-server";
          text = ''exec ${pkgs.python3}/bin/python3 ${./server}/server.py --web ${web} "$@"'';
        };
        # The browser version. Godot and its web template must be the same version, and the template
        # sits in a 1.3 GB archive, so this takes only its 10 MB out of that.
        webTemplate = pkgs.fetchurl {
          name = "godot-4.8-web-template.zip";
          url = "https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_export_templates.tpz";
          curlOptsList = [ "--header" "Range: bytes=1123487587-1133176437" ];
          downloadToTemp = true;
          nativeBuildInputs = [ pkgs.python3 ];
          postFetch = ''
            python3 -c 'import sys, zlib; sys.stdout.buffer.write(zlib.decompress(sys.stdin.buffer.read(), -15))' \
              < $downloadedFile > $out
          '';
          hash = "sha256-209LG2Y1P34z4PGQ3C5gjlCXChmV6K2WKOjShS5XEFo=";
        };
        web = pkgs.runCommand "echsactlytherightamountofmana-web-${version}" {
          nativeBuildInputs = [ pkgs.godot_4_8 ];
        } ''
          export HOME=$TMPDIR
          templates=$HOME/.local/share/godot/export_templates/${lib.replaceStrings [ "-" ] [ "." ] pkgs.godot_4_8.version}
          mkdir -p "$templates" $out
          cp ${webTemplate} "$templates/web_nothreads_release.zip"
          cp -r ${./client} client; chmod -R u+w client
          godot4 --headless --path client --import
          godot4 --headless --path client --export-release Web $out/index.html
          test -s $out/index.wasm -a -s $out/index.pck
          gzip -9n $out/index.{wasm,pck,js}
        '';
        # The game data is built once, so launching is quick and several clients can run at once.
        data = pkgs.runCommand "echsactlytherightamountofmana-${version}.pck" { nativeBuildInputs = [ pkgs.godot_4 ]; } ''
          export HOME=$TMPDIR
          cp -r ${./client} client; chmod -R u+w client
          godot4 --headless --path client --import
          godot4 --headless --path client --export-pack Linux "$PWD/game.pck"
          cp game.pck $out
        '';
        client = pkgs.runCommand "echsactlytherightamountofmana-${version}" {
          inherit version;
          nativeBuildInputs = [ pkgs.makeWrapper ];
          meta.mainProgram = "echsactlytherightamountofmana";
        } ''
          makeWrapper ${pkgs.godot_4}/bin/godot4 $out/bin/echsactlytherightamountofmana --add-flags "--main-pack ${data}"
          install -Dm644 ${./client/icon.png} $out/share/icons/hicolor/256x256/apps/echsactlytherightamountofmana.png
          install -Dm644 ${./packaging/echsactlytherightamountofmana.desktop} $out/share/applications/echsactlytherightamountofmana.desktop
        '';
        default = client;
      };
    in {
      packages = forAll packagesFor;

      overlays.default = final: _: {
        echsactlytherightamountofmana = (packagesFor final).client;
        echsactlytherightamountofmana-server = (packagesFor final).server;
      };

      nixosModules.default = import ./packaging/module.nix self;

      checks = forAll (pkgs: {
        inherit (self.packages.${pkgs.stdenv.hostPlatform.system}) client server;
        tests = pkgs.runCommand "echsactlytherightamountofmana-tests" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          cp ${./server}/* .
          python3 -m unittest
          touch $out
        '';
        # Builds the systemd unit that services.echsactlytherightamountofmana.enable produces.
        module = (lib.nixosSystem {
          modules = [
            self.nixosModules.default
            {
              nixpkgs.hostPlatform = pkgs.stdenv.hostPlatform.system;
              system.stateVersion = lib.trivial.release;
              services.echsactlytherightamountofmana = {
                enable = true;
                openFirewall = true;
                passwordFile = "/var/lib/secrets/wizard-password";
              };
            }
          ];
        }).config.systemd.units."echsactlytherightamountofmana.service".unit;
      });

      devShells = forAll (pkgs: {
        default = pkgs.mkShell { packages = [ pkgs.godot_4 pkgs.python3 ]; };
      });
    };
}
