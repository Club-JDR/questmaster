#!/usr/bin/env bash
# QuestMaster backups: the database and the media library, sent off the host by restic.
#
#   qm-backup.sh [backup]   dump the database, back up the dump, the media and the stack's files (hourly)
#   qm-backup.sh prune      apply the retention (forget + prune), weekly
#   qm-backup.sh verify     restore the latest snapshot and check it (monthly, and once at install)
#
# Runs on the host, as root (the media volume lives under /var/lib/docker), from cron.
# Settings: /etc/questmaster/backup.env, or the file named by QM_BACKUP_CONFIG; see
# backup.env.example next to this script and docs/deployment.md, "Backups".
#
# The single-quoted $POSTGRES_* expand in the db container, from its own environment:
# shellcheck disable=SC2016
set -euo pipefail

config=${QM_BACKUP_CONFIG:-/etc/questmaster/backup.env}
if [[ -r "$config" ]]; then
  set -a
  # shellcheck source=/dev/null
  . "$config"
  set +a
fi

: "${QM_COMPOSE_DIR:?QM_COMPOSE_DIR: the folder of docker-compose.yml and .env}"
: "${RESTIC_REPOSITORY:?RESTIC_REPOSITORY is not set}"
backup_dir=${QM_BACKUP_DIR:-/var/backups/questmaster}
tag=${QM_BACKUP_TAG:-questmaster}
include_env=${QM_BACKUP_INCLUDE_ENV:-1}
ping_url=${QM_BACKUP_PING_URL:-}
dump="$backup_dir/qm.dump"

umask 077

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" >&2; }

# A healthchecks.io-style ping: <url>/start, <url> on success, <url>/fail. Never fails the run.
ping() {
  local suffix=$1
  [[ -n "$ping_url" ]] || return 0
  curl -fsS -m 10 --retry 3 -o /dev/null "$ping_url$suffix" || log "ping $ping_url$suffix failed"
}

# The stack's own folder: compose reads docker-compose.yml and .env (project name included) there.
cd "$QM_COMPOSE_DIR"

compose() { docker compose "$@"; }

# Runs a command in the db container with its own POSTGRES_USER and POSTGRES_DB.
in_db() {
  local script=$1
  compose exec -T db sh -c "$script"
}

# The media volume on the host: QM_MEDIA_DIR, or the mount behind back's /srv/media.
media_dir() {
  if [[ -n "${QM_MEDIA_DIR:-}" ]]; then
    printf '%s\n' "$QM_MEDIA_DIR"
    return
  fi
  local container
  container=$(compose ps -q back)
  [[ -n "$container" ]] || { log "back is not running: set QM_MEDIA_DIR"; return 1; }
  docker inspect -f '{{range .Mounts}}{{if eq .Destination "/srv/media"}}{{.Source}}{{end}}{{end}}' \
    "$container"
}

# Counts the tables a custom-format dump holds data for (read from stdin).
dump_tables() { in_db 'pg_restore -l' | grep -c 'TABLE DATA' || true; }

dump_database() {
  local tmp="$dump.partial" tables
  mkdir -p "$backup_dir"
  # Uncompressed (-Z0): restic then finds the unchanged tables of the last hour's dump and
  # uploads only what changed; it compresses itself (repository format 2).
  in_db 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -Z0' >"$tmp"
  tables=$(dump_tables <"$tmp")
  if [[ "$tables" -lt 15 ]]; then
    log "the dump holds $tables tables of data (expected more than 15): kept as $tmp"
    return 1
  fi
  mv -f "$tmp" "$dump"
  log "database dumped: $(du -h "$dump" | cut -f1), $tables tables"
}

do_backup() {
  local media paths
  dump_database
  media=$(media_dir)
  [[ -d "$media" ]] || { log "media folder not found: $media"; return 1; }
  paths=("$dump" "$media" "$QM_COMPOSE_DIR/docker-compose.yml")
  if [[ "$include_env" = 1 ]]; then
    paths+=("$QM_COMPOSE_DIR/.env")
  fi
  restic backup --tag "$tag" --one-file-system "${paths[@]}"
  log "backup sent: ${paths[*]}"
}

do_prune() {
  restic forget --tag "$tag" \
    --keep-hourly "${QM_BACKUP_KEEP_HOURLY:-24}" \
    --keep-daily "${QM_BACKUP_KEEP_DAILY:-30}" \
    --keep-monthly "${QM_BACKUP_KEEP_MONTHLY:-6}" \
    --prune
  restic check
}

# Compares a table's row count in the live database and in the restored one.
compare_count() {
  local table=$1 live restored
  live=$(in_db "psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -tAc 'select count(*) from \"$table\"'")
  restored=$(in_db "psql -U \"\$POSTGRES_USER\" -d qm_restore_check -tAc 'select count(*) from \"$table\"'")
  log "$table: $restored restored, $live live"
  [[ "$restored" -gt 0 ]]
}

verify_tmp=""

cleanup_verify() {
  [[ -n "$verify_tmp" ]] || return 0
  rm -rf "$verify_tmp"
  in_db 'dropdb -U "$POSTGRES_USER" --if-exists qm_restore_check' || true
}

do_verify() {
  local media live_files saved_files status=0
  verify_tmp=$(mktemp -d)

  restic dump --tag "$tag" latest "$dump" >"$verify_tmp/qm.dump"
  log "dump restored from the latest snapshot: $(dump_tables <"$verify_tmp/qm.dump") tables"
  in_db 'dropdb -U "$POSTGRES_USER" --if-exists qm_restore_check'
  in_db 'createdb -U "$POSTGRES_USER" qm_restore_check'
  in_db 'pg_restore -U "$POSTGRES_USER" -d qm_restore_check --no-owner --exit-on-error' \
    <"$verify_tmp/qm.dump"
  for table in user game game_session system vtt post; do
    compare_count "$table" || status=1
  done

  media=$(media_dir)
  # Files and folders on both sides; only what predates the last dump (an upload since then
  # is not in the snapshot yet).
  live_files=$(find "$media" -mindepth 1 ! -newer "$dump" | wc -l)
  saved_files=$(restic ls --tag "$tag" latest "$media" --recursive | grep -cF "$media/" || true)
  log "media: $saved_files entries in the snapshot, $live_files live"
  [[ "$saved_files" -ge "$live_files" ]] || status=1

  restic check --read-data-subset=5%
  return "$status"
}

# Exit trap: cleans up, logs the outcome and pings success or failure.
finish() {
  local code=$?
  cleanup_verify
  if [[ "$code" -eq 0 ]]; then
    log "$command: done"
    if [[ "$command" = backup ]]; then ping ""; fi
  else
    log "$command: FAILED ($code)"
    ping /fail
  fi
  exit "$code"
}

command=${1:-backup}

main() {
  case "$command" in
    backup | prune | verify) ;;
    *) printf 'usage: %s [backup|prune|verify]\n' "$0" >&2; exit 2 ;;
  esac
  # One run at a time: a slow upload must not meet the next hour's run, nor a prune. Wait up
  # to 50 minutes for the other run rather than skip this one (a skipped hour pings nothing).
  exec 9>"${QM_BACKUP_LOCK:-/run/lock/qm-backup.lock}"
  flock -w 3000 9 || { log "another qm-backup run still holds the lock"; exit 1; }

  if [[ "$command" = backup ]]; then ping /start; fi
  # Not under `if`: set -e must stop the run at the first failed step.
  trap finish EXIT
  "do_$command"
}

main
