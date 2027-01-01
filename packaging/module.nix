self:
{ config, lib, pkgs, ... }:
let
  cfg = config.services.echsactlytherightamountofmana;
in {
  options.services.echsactlytherightamountofmana = {
    enable = lib.mkEnableOption "the Echsactlytherightamountofmana game server";
    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.server;
      defaultText = lib.literalMD "the `server` package of this flake";
      description = "Server package to run.";
    };
    address = lib.mkOption {
      type = lib.types.str;
      default = "0.0.0.0";
      description = "Address to listen on.";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 7777;
      description = "TCP port to listen on.";
    };
    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Open the port in the firewall. The server has no password.";
    };
  };

  config = lib.mkIf cfg.enable {
    networking.firewall.allowedTCPPorts = lib.mkIf cfg.openFirewall [ cfg.port ];
    systemd.services.echsactlytherightamountofmana = {
      description = "Echsactlytherightamountofmana game server";
      wantedBy = [ "multi-user.target" ];
      after = [ "network.target" ];
      serviceConfig = {
        ExecStart = "${lib.getExe cfg.package} --host ${cfg.address} --port ${toString cfg.port}";
        Restart = "on-failure";
        DynamicUser = true;
        ProtectHome = true;
      };
    };
  };
}
