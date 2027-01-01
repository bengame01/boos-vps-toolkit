#!/usr/bin/env bash
# BOOS SSH Root Setup v1.0 - Debian / Ubuntu, existing key only.
set -Eeuo pipefail
umask 077
die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || die 'Run with sudo bash BOOS-SSH-Root-v1.0.sh'
user=${1:-${SUDO_USER:-}}
case "$user" in ubuntu|admin) ;; *) die 'Specify ubuntu or admin as the first argument.';; esac
home=$(getent passwd "$user" | cut -d: -f6)
[[ -n "$home" ]] || die 'Source account not found.'
source_keys="$home/.ssh/authorized_keys"
[[ -s "$source_keys" && -f "$source_keys" ]] || die 'No existing public keys found.'
command -v ssh-keygen >/dev/null || die 'ssh-keygen not installed.'
ssh-keygen -l -f "$source_keys" >/dev/null || die 'Cannot validate source public keys.'
sshd=$(command -v sshd || true)
[[ -n "$sshd" ]] || die 'sshd not installed.'
config=/etc/ssh/sshd_config
target=/root/.ssh/authorized_keys
[[ -f "$config" && ! -L "$config" && ! -L /root/.ssh && ! -L "$target" ]] || die 'Unexpected SSH path; manual review required.'
[[ ! -e "$target" || -f "$target" ]] || die 'Unexpected root key file.'
"$sshd" -t || die 'Existing SSH configuration is invalid.'
service=''
for s in ssh.service sshd.service; do
  if systemctl is-active --quiet "$s"; then service="$s"; break; fi
done
[[ -n "$service" ]] || die 'No active supported SSH service; no changes made.'
context="user=root,host=localhost,addr=127.0.0.1"
if [[ -n ${SSH_CONNECTION:-} ]]; then
  read -r addr _ laddr lport <<<"$SSH_CONNECTION"
  context="user=root,host=$addr,addr=$addr,laddr=$laddr,lport=$lport"
fi
backup=$(mktemp -d /root/boos-ssh-backup.XXXXXXXX)
cp -a "$config" "$backup/sshd_config"
if [[ -e "$target" ]]; then cp -a "$target" "$backup/authorized_keys"; fi
cat > "$backup/rollback.sh" <<ROLLBACK
#!/usr/bin/env bash
set -eu
cp -a '$backup/sshd_config' '$config'
if [[ -f '$backup/authorized_keys' ]]; then
  cp -a '$backup/authorized_keys' '$target'
else
  rm -f '$target'
fi
'$sshd' -t
systemctl reload '$service'
ROLLBACK
chmod 700 "$backup/rollback.sh"
rollback(){ trap - ERR; echo 'Setup failed. Restoring previous SSH configuration and keys.' >&2; bash "$backup/rollback.sh" || echo "Automatic rollback failed; review $backup" >&2; exit 1; }
trap rollback ERR
echo "Source account: $user"
echo 'All existing public keys of that account will receive root login access.'
install -d -m 700 /root/.ssh
{
  cat "$source_keys"; printf '\n'
  if [[ -f "$backup/authorized_keys" ]]; then cat "$backup/authorized_keys"; fi
} | awk 'NF && !seen[$0]++' > "$backup/merged_keys"
install -o root -g root -m 600 "$backup/merged_keys" "$target"
effective=$("$sshd" -T -C "$context")
if ! grep -Eq '^permitrootlogin (prohibit-password|without-password)$' <<<"$effective"; then
  { printf '# BOOS managed: root SSH key only\nPermitRootLogin prohibit-password\n'; cat "$backup/sshd_config"; } > "$backup/new_config"
  cat "$backup/new_config" > "$config"
fi
"$sshd" -t
effective=$("$sshd" -T -C "$context")
grep -Eq '^permitrootlogin (prohibit-password|without-password)$' <<<"$effective"
grep -q '^pubkeyauthentication yes$' <<<"$effective"
grep -Eq '^authorizedkeysfile .*([^ ]* )?([.]ssh/authorized_keys|%h/[.]ssh/authorized_keys|/root/[.]ssh/authorized_keys)( |$)' <<<"$effective"
systemctl reload "$service"
trap - ERR
printf '\nBOOS SSH configured. Keep this session open and test root with your existing private key in a NEW session.\n'
printf 'Rollback: sudo bash %s/rollback.sh\n' "$backup"
printf 'No password login enabled. Original account, port and firewall unchanged.\n'
