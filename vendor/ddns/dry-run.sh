#!/usr/bin/env bash
# Standalone read-only preflight; safe to run without installation.
set -u
printf 'BOOS DDNS Manager v1.0.0-dev.2 — Universal Dry Run\n'
uname -sm
if [ -r /etc/os-release ]; then grep -E '^(ID|VERSION_ID)=' /etc/os-release; fi
blocked=0
for cmd in bash python3 curl ip systemctl install; do
  if command -v "$cmd" >/dev/null 2>&1; then printf 'OK %s\n' "$cmd"
  else printf 'MISSING %s\n' "$cmd"; blocked=1; fi
done
if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import sys; sys.exit(sys.version_info < (3,9))'; then
  echo 'BLOCK: Python >= 3.9 required'; blocked=1
fi
if [ -d /run/systemd/system ]; then echo 'systemd detected'
else echo 'BLOCK: running systemd required'; blocked=1; fi
if [ -e /usr/local/bin/boos ] || [ -L /usr/local/bin/boos ]; then
  echo 'PRESERVE: /usr/local/bin/boos (Socat or other manager)'
fi
for p in /etc/bens-hkt-ddns /opt/boos-ddns /etc/boos-ddns.env /etc/boos-ddns /etc/ddclient.conf /etc/ddclient /etc/inadyn.conf /etc/duckdns /etc/cloudflare-ddns /usr/local/bin/boos-ddns.sh; do
  if [ -e "$p" ] || [ -L "$p" ]; then printf 'LEGACY BLOCK: %s\n' "$p"; blocked=1; fi
done
for p in /etc/boos-ddns-manager /opt/boos-ddns-manager /usr/local/bin/boos-ddns /etc/systemd/system/boos-ddns-manager.service /etc/systemd/system/boos-ddns-manager.timer; do
  if [ -e "$p" ] || [ -L "$p" ]; then printf 'EXISTING BLOCK: %s\n' "$p"; blocked=1; fi
done
if command -v systemctl >/dev/null 2>&1; then
  if units="$(systemctl list-unit-files --no-legend --no-pager 2>/dev/null)"; then
    printf '%s\n' "$units" | grep -Ei 'ddns|ddclient|inadyn|duckdns|socat|v2bx|xray|komari' || true
    if printf '%s\n' "$units" | awk '{print $1}' | grep -Ei 'ddns|ddclient|inadyn|duckdns|dynamic[-_]?dns' | grep -Ev '^boos-ddns-manager\.(timer|service)$' >/dev/null; then
      echo 'BLOCK: possible other DDNS unit'; blocked=1
    fi
  else echo 'BLOCK: cannot inspect service inventory'; blocked=1; fi
fi
echo 'Dry Run finished: no package, service, configuration or DNS changes.'
[ "$blocked" -eq 0 ] || exit 2
