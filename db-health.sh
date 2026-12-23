#!/bin/sh
set -eu
pg_isready -h 127.0.0.1 -U postgres >/dev/null
# Run once per container, after the final server starts. Local socket only.
if [ ! -f /tmp/findinghub-password-set ]; then
  psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres <<'SQL'
\getenv pass POSTGRES_PASSWORD
ALTER ROLE postgres PASSWORD :'pass';
SQL
  touch /tmp/findinghub-password-set
fi
PGPASSWORD="$POSTGRES_PASSWORD" psql -X -h 127.0.0.1 -U postgres -d postgres -c 'select 1' >/dev/null
