#!/bin/bash
# Install beside compose.yaml. The operator holds the decryption key off-host.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
mkdir -p backups
exec 9>backups/.lock
flock -n 9
name="reticule-$(date -u +%Y%m%dT%H%M%SZ)"
out="backups/$name.tar.age"
# Build the archive in memory-backed storage. Never include the signing-key
# encryption secret in a database backup.
work=$(mktemp -d /dev/shm/reticule.XXXXXXXX)
trap 'rm -f "$work/reticule.dump" "$out.part"; rmdir "$work"' EXIT
docker compose exec -T db pg_dump -U reticula -Fc reticula > "$work/reticule.dump"
docker compose exec -T db pg_restore --list < "$work/reticule.dump" >/dev/null
tar -cf - .env -C "$work" reticule.dump | age -R backup-recipient.pub > "$out.part"
mv "$out.part" "$out"
ssh-keygen -Y sign -q -f backup-signing.key -n reticule-backup "$out"
ssh-keygen -Y verify -f allowed_signers -I reticule-backup -n reticule-backup -s "$out.sig" < "$out"
find backups -type f \( -name 'reticule-*.tar.age' -o -name 'reticule-*.tar.age.sig' \) -mtime +14 -delete
