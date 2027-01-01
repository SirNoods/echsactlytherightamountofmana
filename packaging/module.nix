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
      description = "Address to listen on. Use 127.0.0.1 behind a reverse proxy.";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 7777;
      description = "TCP port to listen on.";
    };
    passwordFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      example = "/var/lib/secrets/wizard-password";
      description = ''
        File with the password needed to open a lobby. Without it, anyone can open one.
        Players with a link to a lobby don't need it.
        Give the path as a string, so that the file is not copied into the Nix store.
        The file only has to be readable by root.
      '';
    };
    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Open the port in the firewall. Set passwordFile too if strangers can reach it.";
    };
  };

  config = lib.mkIf cfg.enable {
    networking.firewall.allowedTCPPorts = lib.mkIf cfg.openFirewall [ cfg.port ];
    systemd.services.echsactlytherightamountofmana = {
      description = "Echsactlytherightamountofmana game server";
      wantedBy = [ "multi-user.target" ];
      after = [ "network.target" ];
      serviceConfig = {
        ExecStart = "${lib.getExe cfg.package} --host ${cfg.address} --port ${toString cfg.port}"
          + lib.optionalString (cfg.passwordFile != null) " --password-file %d/password";
        LoadCredential = lib.mkIf (cfg.passwordFile != null) [ "password:${cfg.passwordFile}" ];
        Restart = "on-failure";
        DynamicUser = true;
        ProtectHome = true;
      };
    };
  };
}
