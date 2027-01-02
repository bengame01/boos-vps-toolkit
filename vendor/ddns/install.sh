#!/usr/bin/env bash
# Default: read-only. Explicit --install required to change this machine.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
case "${1:---dry-run}" in
  --dry-run)
    bash dry-run.sh
    python3 ddns.py preflight
    echo 'PASS: local preflight only; no DNS writes or service changes.'
    exit 0;;
  --install) ;;
  *) echo 'Usage: bash install.sh [--dry-run|--install]'; exit 2;;
esac
[ "$#" -eq 1 ] || exit 2
[ "$(id -u)" -eq 0 ] || { echo '請使用 sudo -i'; exit 1; }
bash dry-run.sh
python3 ddns.py preflight
for f in ddns.py upgrade.py boos-ddns.sh systemd/boos-ddns-manager.service systemd/boos-ddns-manager.timer VERSION; do
  [ -f "$f" ] || { echo "Missing file: $f"; exit 1; }
done
# Check unit names including vendor units and masks. No dispatcher overwrite.
for unit in boos-ddns-manager.service boos-ddns-manager.timer; do
  state="$(systemctl show "$unit" -p LoadState --value 2>/dev/null || true)"
  [ "$state" = "not-found" ] || { echo "BLOCK: unit exists or unavailable ($unit)"; exit 1; }
done
opt=/opt/boos-ddns-manager
cfg=/etc/boos-ddns-manager
bin=/usr/local/bin/boos-ddns
service=/etc/systemd/system/boos-ddns-manager.service
timer=/etc/systemd/system/boos-ddns-manager.timer
for p in "$opt" "$cfg" "$bin" "$service" "$timer"; do
  [ ! -e "$p" ] && [ ! -L "$p" ] || { echo "BLOCK: $p exists"; exit 1; }
done
# Own paths only; refuse unexpected existing files; never touch other services.
made_opt=0 made_cfg=0 made_bin=0 made_service=0 made_timer=0 unit_reload=0
rollback() {
  code=$?
  trap - EXIT
  if [ "$code" -ne 0 ]; then
    echo 'Install failed; cleaning only artifacts created by this installer.'
    if [ "$unit_reload" -eq 1 ]; then
      systemctl disable --now boos-ddns-manager.timer >/dev/null 2>&1 || true
      systemctl stop boos-ddns-manager.service >/dev/null 2>&1 || true
    fi
    [ "$made_timer" -eq 0 ] || rm -f -- "$timer"
    [ "$made_service" -eq 0 ] || rm -f -- "$service"
    [ "$made_bin" -eq 0 ] || rm -f -- "$bin"
    [ "$made_cfg" -eq 0 ] || { rm -f -- "$cfg/config.json"; rmdir -- "$cfg" || true; }
    [ "$made_opt" -eq 0 ] || { rm -f -- "$opt/ddns.py" "$opt/upgrade.py" "$opt/boos-ddns.sh" "$opt/VERSION"; rmdir -- "$opt" || true; }
    if [ "$unit_reload" -eq 1 ]; then systemctl daemon-reload || true; fi
  fi
  exit "$code"
}
trap rollback EXIT
mkdir -m 0755 -- "$opt"; made_opt=1
mkdir -m 0700 -- "$cfg"; made_cfg=1
install -m 0644 ddns.py upgrade.py VERSION "$opt/"
install -m 0755 boos-ddns.sh "$opt/"
# Empty configuration. No token, DNS target, or API call at install.
printf '%s\n' '{"schema":1,"mode":"dual","ipv6_interface":"","records":[]}' > "$cfg/config.json"
chmod 0600 "$cfg/config.json"
# noclobber ensures no pre-existing launcher or unit is overwritten.
(set -o noclobber; cat boos-ddns.sh > "$bin"); made_bin=1
chmod 0755 "$bin"
(set -o noclobber; cat systemd/boos-ddns-manager.service > "$service"); made_service=1
chmod 0644 "$service"
(set -o noclobber; cat systemd/boos-ddns-manager.timer > "$timer"); made_timer=1
chmod 0644 "$timer"
unit_reload=1
systemctl daemon-reload
systemctl enable --now boos-ddns-manager.timer
systemctl is-enabled --quiet boos-ddns-manager.timer
systemctl is-active --quiet boos-ddns-manager.timer
trap - EXIT
echo 'BOOS DDNS installed (empty configuration; no DNS records touched).'
echo 'Run boos-ddns --help. Add a record only after manual authorization.'
