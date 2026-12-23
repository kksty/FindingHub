#!/bin/bash
set -euo pipefail
umask 077
sql() { psql -XqAt -v ON_ERROR_STOP=1 "$@"; }

if [[ $1 == watch ]]; then
  while true; do
    if ! bash /backup.sh tick; then
      echo 'Backup failed. Retrying in five minutes.' >&2
      sql -c "UPDATE backup_policy SET state='failed',retry_after=extract(epoch from now())::bigint+300 WHERE id=1" || true
    fi
    sleep 15
  done
fi
exec 9>/backup/.findinghub.lock
flock -w 120 9
if [[ $1 == tick ]]; then
  policy=$(sql -c "UPDATE backup_policy SET heartbeat=extract(epoch from now())::bigint WHERE id=1 RETURNING folder,keep_count, heartbeat>=retry_after AND (requested OR (enabled AND heartbeat-last_success>=days*86400))")
  IFS='|' read -r folder keep due <<< "$policy"
  [[ $due == t ]] || exit 0
  [[ $folder =~ ^[a-zA-Z0-9_-]{1,64}$ && $keep =~ ^[1-9][0-9]*$ && $folder != upgrades ]]
  sql -c "UPDATE backup_policy SET state='running' WHERE id=1"
  prefix=findinghub
elif [[ $1 == upgrade ]]; then
  folder=upgrades
  prefix=pre-upgrade
else
  exit 2
fi
dir=/backup/$folder
[[ ! -L $dir ]]
mkdir -p "$dir"
name=$prefix-$(date -u +%Y%m%dT%H%M%S%NZ).tar.gz
work=$(mktemp -d)
tmp=$dir/.$name.partial
trap 'rm -rf -- "$work"; rm -f -- "$tmp"' EXIT
cd "$work"
mkdir files
# Project mutations and attachment publication acquire a row lock first.
# Keep the lock only for the dump and file copy.
sql <<'SQL'
BEGIN;
LOCK TABLE projects IN EXCLUSIVE MODE;
\o revision.txt
SELECT version_num FROM alembic_version;
\o
\! pg_dump -Fc --exclude-table-data=public.tokens -f hub.dump && cp -a /files/. files/ && touch ok
COMMIT;
SQL
test -e ok
pg_restore --list hub.dump >/dev/null
find files -type f \( -name 'pending-*' -o -name '*.zip' \) -delete
find files -type l -print -quit | grep -q . && exit 1
find files hub.dump revision.txt -type f -print0 | xargs -0 sha256sum >SHA256SUMS
tar -czf "$tmp" hub.dump revision.txt files SHA256SUMS
tar -dzf "$tmp"
mv "$tmp" "$dir/$name"
echo "Verified $folder/$name"
if [[ $1 == tick ]]; then
  mapfile -t old < <(find "$dir" -maxdepth 1 -type f -regextype posix-extended -regex '.*/findinghub-[0-9]{8}T[0-9]{15}Z\.tar\.gz' | sort -r)
  for path in "${old[@]:keep}"; do rm -- "$path"; done
  sql -c "UPDATE backup_policy SET state='ok',filename='$folder/$name',requested=false,last_success=extract(epoch from now())::bigint,retry_after=0 WHERE id=1"
fi
