#!/bin/sh
set -eu
umask 077
export RESTIC_CACHE_DIR=/work/cache
export TZ=UTC

snapshot() {
    [ "$STORAGE_BACKEND" = local ] || { echo "Requer plano de cópia e versionamento próprio para S3" >&2; return 1; }
    [ "${#RESTIC_PASSWORD}" -ge 32 ] && [ "$RESTIC_PASSWORD" != "$SECRET_KEY" ] &&
        [ "$RESTIC_PASSWORD" != "$ENCRYPTION_KEY" ] || { echo "Senha do cofre inválida" >&2; return 1; }
    if [ ! -f /vault/config ]; then restic init; fi
    mkdir -p /work/export
    pg_dump --no-owner --no-privileges -Fc -f /work/export/db.dump
    printf '%s' "$SECRET_KEY" > /work/export/secret
    printf '%s' "$ENCRYPTION_KEY" > /work/export/encryption
    printf '%s' "$PREVIOUS_ENCRYPTION_KEYS" > /work/export/previous.json
    restic backup --json --host saude --tag saude-pendente /work/export /uploads > /work/result
    id=$(sed -nE 's/.*"snapshot_id":[[:space:]]*"([a-f0-9]+)".*/\1/p' /work/result)
    test -n "$id"
    restic check --quiet
    # só publica e aplica retenção após restaurar este exato conjunto
    verify "$id"
    restic tag --set saude-local "$id" --quiet
    restic forget --host saude --tag saude-local --group-by host,tags --keep-daily 30 --keep-weekly 8 --prune --quiet
    # diretórios exclusivos do tmpfs deste contêiner, sem dados de origem
    find /work/export /work/check /work/pg -depth -delete
    touch /work/last_ok
    echo "Cópia concluída $(date -u)"
}

verify() (
    # somente o servidor local temporário pode receber comandos de restauração
    unset PGPASSWORD
    export PGHOST=/work/pg PGUSER=postgres PGDATABASE=postgres
    if command -v su-exec >/dev/null; then runas=su-exec; else runas=gosu; fi
    start=$(date +%s)
    if [ "$1" = latest ]; then
        restic --no-lock restore latest --host saude --tag saude-local --target /work/check --verify
    else
        restic --no-lock restore "$1" --target /work/check --verify
    fi
    test -s /work/check/work/export/secret
    test -s /work/check/work/export/previous.json
    test -f /work/check/work/export/encryption
    mkdir /work/pg
    chown postgres /work/pg
    "$runas" postgres initdb -D /work/pg/data --auth-local=trust --auth-host=reject >/dev/null
    "$runas" postgres pg_ctl -D /work/pg/data -o "-k /work/pg -c listen_addresses=''" -w start >/dev/null
    trap '"$runas" postgres pg_ctl -D /work/pg/data -m fast -w stop >/dev/null' EXIT
    pg_restore -e --no-owner --no-privileges -d postgres /work/check/work/export/db.dump
    psql -X -v ON_ERROR_STOP=1 -At > /work/paths <<'SQL'
SELECT file_path FROM clinical_tests WHERE file_path IS NOT NULL
UNION SELECT photo_path FROM physical_evolutions WHERE photo_path IS NOT NULL
UNION SELECT photo_side_path FROM physical_evolutions WHERE photo_side_path IS NOT NULL
UNION SELECT photo_back_path FROM physical_evolutions WHERE photo_back_path IS NOT NULL;
SQL
    count=0
    while IFS= read -r object; do
        printf '%s\n' "$object" | grep -Eq '^(clinical|physical)/[0-9]+/[A-Za-z0-9_-]+\.[a-zA-Z0-9]+$'
        test -s "/work/check/uploads/$object" || { echo "Anexo ausente" >&2; exit 1; }
        count=$((count+1))
    done < /work/paths
    psql -X -v ON_ERROR_STOP=1 -Atc "SELECT version_num, (SELECT count(*) FROM users) FROM alembic_version"
    echo "Restauração verificada em $(($(date +%s)-start))s com $count anexos"
)

case "${1:-}" in
    once) snapshot ;;
    schedule) while true; do snapshot; sleep 82800; done ;;
    verify) verify "${2:-latest}" ;;
    *) exit 2 ;;
esac
