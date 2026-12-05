#!/usr/bin/env bash
# QuestMaster deploys on the production host, from one release tag to another (2.0.0 onwards).
#
#   deploy.sh [--yes] <tag>                  deploy <tag>, such as v2.0.1
#   deploy.sh --prepare [--env FILE] <tag>   only the checks and the image pulls: nothing stops
#   deploy.sh --rollback [--yes] <folder>    back to what a deploy saved in <folder>
#
# Runs in the stack's folder, a git clone of the repository (the Compose project is named after
# the folder), as a user allowed to run docker. A deploy or a rollback wants no local change to
# the tracked files; --prepare does not mind them.
# A deploy:
#   1. fetches the tags, checks .env against the tag's deploy/env.spec, pulls the tag's images
#      (--prepare stops here; --env checks another file, a .env being written for the tag);
#   2. stops the application containers (the proxy shows its maintenance page) and saves the
#      database, .env, the commit, the running version and services in $QM_DEPLOY_DIR/<date>-<tag>;
#   3. checks the tag out, writes TAG in .env, starts `back` alone (it runs the migrations), then
#      everything else, and checks that /api/v1/health/ answers the new version.
# A failure says what state it leaves and how to undo it. The last 3 saves are kept: they hold
# the database and the secrets (mode 700).
#
# Settings (environment): QM_DEPLOY_DIR (~/deploys); QM_PREVIOUS_TAG, the running version when
# neither .env nor the containers tell it; QM_HEALTH_URL (http://127.0.0.1:8000/api/v1/health/).
#
# The single-quoted $POSTGRES_* expand in the db container, from its own environment:
# shellcheck disable=SC2016
set -euo pipefail
umask 077

repo_dir=${QM_DEPLOY_REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
deploy_dir=${QM_DEPLOY_DIR:-$HOME/deploys}
health_url=${QM_HEALTH_URL:-http://127.0.0.1:8000/api/v1/health/}
tag_pattern='^v[0-9]+\.[0-9]+\.[0-9]+$'
keep_saves=3

mode=deploy
assume_yes=0
env_file=.env
target=""
args=()
tmp_dir=""
stage=""
save=""
from=""
stopped=""

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" >&2; }
die() {
  log "ERROR: $*"
  exit 1
}
compose() { docker compose "$@"; }

usage() {
  printf 'usage: %s [--yes] <tag>\n       %s --prepare [--env FILE] <tag>\n       %s --rollback [--yes] <folder>\n' \
    deploy.sh deploy.sh deploy.sh >&2
  exit "${1:-2}"
}

# What a failure leaves behind, and how to get out of it.
on_exit() {
  local code=$?
  [[ -z "$tmp_dir" ]] || rm -rf "$tmp_dir"
  [[ "$code" -ne 0 ]] || return 0
  case $stage in
    stopped)
      log "nothing changed yet, but these are stopped: TAG=$from docker compose up -d $stopped" ;;
    deploying)
      log "half-deployed. Undo: deploy/deploy.sh --rollback $save" ;;
    rolling-back)
      log "the rollback stopped half-way: finish it by hand (docs/deployment.md, Restore) from $save" ;;
    *) ;; # nothing under way: nothing to undo
  esac
}
trap on_exit EXIT

confirm() {
  local answer=""
  [[ "$assume_yes" = 0 ]] || return 0
  printf '%s [y/N] ' "$1" >&2
  read -r answer || true
  case $answer in
    y | Y | yes | o | O | oui) ;;
    *) die "stopped, nothing changed" ;;
  esac
}

abs_path() {
  local path=$1
  case $path in
    /*) printf '%s' "$path" ;;
    *) printf '%s/%s' "$PWD" "$path" ;;
  esac
}

# The value of KEY in an env file, as docker compose reads it: the last line wins, quotes and a
# trailing comment are dropped. Fails when the key is absent.
env_value() {
  local file=$1 key=$2 line
  line=$(grep -E "^[[:space:]]*(export[[:space:]]+)?$key[[:space:]]*=" "$file" | tail -n 1 || true)
  [[ -n "$line" ]] || return 1
  line=${line#*=}
  line=${line#"${line%%[![:space:]]*}"}
  case $line in
    \"*) line=${line#\"} && line=${line%%\"*} ;;
    \'*) line=${line#\'} && line=${line%%\'*} ;;
    *) line=${line%%[[:space:]]#*} && line=${line%"${line##*[![:space:]]}"} ;;
  esac
  printf '%s' "$line"
}

# Checks an env file against a deploy/env.spec (its header says how), plus what holds for every
# version: no URL on localhost, signing secrets of 32 characters at least (config/settings.py).
# Lists every problem, then stops if there is one.
check_env() {
  local file=$1 spec=$2 errors=0 rule key value
  [[ -r "$file" ]] || die "$file: not found or not readable"
  while read -r rule _; do
    case $rule in
      '' | '#'*) continue ;;
      '!'*=*)
        key=${rule#!} && key=${key%%=*}
        if value=$(env_value "$file" "$key") && [[ "$value" = "${rule#*=}" ]]; then
          log "$file: $key=$value is not for production" && errors=$((errors + 1))
        fi ;;
      '!'*)
        key=${rule#!}
        if value=$(env_value "$file" "$key") && [[ -n "$value" ]]; then
          log "$file: $key must go" && errors=$((errors + 1))
        fi ;;
      '?'*)
        key=${rule#?}
        if ! value=$(env_value "$file" "$key") || [[ -z "$value" ]]; then
          log "$file: $key is not set (recommended)"
        fi ;;
      *)
        if ! value=$(env_value "$file" "$rule") || [[ -z "$value" ]]; then
          log "$file: $rule is missing" && errors=$((errors + 1))
        fi ;;
    esac
  done <"$spec"
  while IFS= read -r key; do
    value=$(env_value "$file" "$key") || continue
    case $value in
      *localhost* | *127.0.0.1*) log "$file: $key points at $value" && errors=$((errors + 1)) ;;
      *) ;;
    esac
  done < <(grep -oE '^[[:space:]]*(export[[:space:]]+)?[A-Z0-9_]+_(URL|URI)[[:space:]]*=' "$file" |
    sed -E 's/^[[:space:]]*(export[[:space:]]+)?//; s/[[:space:]]*=$//' | sort -u)
  for key in FLASK_AUTH_SECRET JWT_SECRET_KEY SITE_PREVIEW_SECRET; do
    if value=$(env_value "$file" "$key") && [[ -n "$value" ]] && [[ "${#value}" -lt 32 ]]; then
      log "$file: $key is shorter than 32 characters" && errors=$((errors + 1))
    fi
  done
  [[ "$errors" -eq 0 ]] || die "$file: $errors problem(s), nothing changed"
  log "$file: complete"
}

# A deploy or a rollback checks commits out: no local change to lose. --prepare changes nothing.
check_clean_tree() {
  if ! git diff --quiet HEAD --; then
    git status --short --untracked-files=no >&2
    die "local changes to tracked files (above): save them elsewhere, then git checkout -- <file>"
  fi
}

fetch_tag() {
  local tag=$1
  [[ $tag =~ $tag_pattern ]] || die "$tag: expected a release tag, such as v2.0.1"
  [[ -n "${QM_DEPLOY_FETCHED:-}" ]] || git fetch --quiet --tags origin
  git rev-parse -q --verify "refs/tags/$tag^{commit}" >/dev/null || die "$tag: no such tag on origin"
}

# Runs this command again from a temporary copy: checking a tag out rewrites this file, and bash
# reads a script as it runs. The copy is the target tag's own deploy.sh when it has one.
run_from_copy() {
  local tag=$1 copy
  copy=$(mktemp "${TMPDIR:-/tmp}/qm-deploy.XXXXXX")
  if [[ -n "$tag" ]] && git cat-file -e "$tag:deploy/deploy.sh" 2>/dev/null; then
    git show "$tag:deploy/deploy.sh" >"$copy"
  else
    cat "${BASH_SOURCE[0]}" >"$copy"
  fi
  export QM_DEPLOY_COPY=$copy QM_DEPLOY_REPO=$repo_dir QM_DEPLOY_FETCHED=1
  exec bash "$copy" "${args[@]}"
}

running_services() { compose ps --services --status running; }

# Running services other than db and redis.
app_services() { running_services | grep -vxE 'db|redis' || true; }

is_running() {
  local service=$1
  running_services | grep -x "$service" >/dev/null
}

# The version running now: QM_PREVIOUS_TAG, else TAG in .env, else the tag of the QuestMaster image
# a container of this Compose project runs (1.x was started with TAG=… on the command line).
running_tag() {
  local tag=${QM_PREVIOUS_TAG:-} project
  [[ -n "$tag" ]] || tag=$(env_value .env TAG || true)
  if [[ -z "$tag" ]]; then
    project=$(env_value .env COMPOSE_PROJECT_NAME || basename "$PWD")
    tag=$(docker ps --filter "label=com.docker.compose.project=$project" --format '{{.Image}}' |
      sed -n 's|^ghcr\.io/club-jdr/questmaster:\(v[0-9.]*\)$|\1|p' | sort -u)
  fi
  [[ $tag =~ $tag_pattern ]] || die "cannot tell the running version (found '$tag'): set QM_PREVIOUS_TAG=vX.Y.Z"
  printf '%s' "$tag"
}

set_env_tag() {
  local file=$1 tag=$2
  if grep -qE '^[[:space:]]*TAG[[:space:]]*=' "$file"; then
    sed -i -E "s/^[[:space:]]*TAG[[:space:]]*=.*/TAG=$tag/" "$file"
  else
    [[ -z "$(tail -c 1 "$file")" ]] || printf '\n' >>"$file"
    printf 'TAG=%s\n' "$tag" >>"$file"
  fi
}

dump_database() {
  local dump=$1 tables
  is_running db || die "db is not running"
  compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"$dump"
  tables=$(compose exec -T db pg_restore -l <"$dump" | grep -c 'TABLE DATA' || true)
  [[ "$tables" -gt 15 ]] || die "the dump holds $tables tables of data (expected more than 15): $dump"
  log "database saved: $dump ($(du -h "$dump" | cut -f1), $tables tables)"
}

check_health() {
  local tag=$1 body=""
  for _ in $(seq 1 30); do
    body=$(curl -fsS -m 5 "$health_url" 2>/dev/null) && break
    sleep 2
  done
  [[ $body =~ \"version\"[[:space:]]*:[[:space:]]*\"v?${tag#v}\" ]] ||
    die "health check: expected $tag, got ${body:-no answer} ($health_url)"
  log "$health_url answers $tag"
}

# Files the tag adds that already exist untracked here: the checkout would refuse them half-way.
check_checkout() {
  local tag=$1 file blocked=""
  while IFS= read -r file; do
    [[ ! -e "$file" ]] || blocked="$blocked $file"
  done < <(git diff --name-only --diff-filter=A HEAD "$tag")
  [[ -z "$blocked" ]] || die "untracked files in the way of $tag:$blocked"
}

# Checks an env file and pulls the tag's images. Stops nothing, changes nothing but the images.
prepare() {
  local tag=$1 file=$2 value images image
  tmp_dir=$(mktemp -d)
  git show "$tag:deploy/env.spec" >"$tmp_dir/env.spec" 2>/dev/null || die "$tag has no deploy/env.spec"
  check_env "$file" "$tmp_dir/env.spec"
  value=$(env_value "$file" TAG || true)
  if [[ "$file" != .env ]] && [[ "$value" != "$tag" ]]; then
    die "$file: TAG=${value:-(none)}, expected $tag"
  fi
  check_checkout "$tag"
  git show "$tag:docker-compose.yml" >"$tmp_dir/docker-compose.yml"
  images=$(TAG=$tag compose --project-directory "$repo_dir" -f "$tmp_dir/docker-compose.yml" \
    --env-file "$file" config | sed -n 's/^[[:space:]]*image:[[:space:]]*//p' | sort -u)
  [[ -n "$images" ]] || die "no image in $tag's docker-compose.yml"
  for image in $images; do
    case $image in
      *:latest | *:dev) die "$image: $tag's compose file should name a version" ;;
      *) ;;
    esac
    log "pulling $image"
    docker pull --quiet "$image" >/dev/null
  done
  log "$tag is ready to deploy"
}

prune_saves() {
  local old
  old=$(find "$deploy_dir" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*-v*' | sort | head -n "-$keep_saves")
  [[ -z "$old" ]] || { log "removing older saves: $(echo "$old" | tr '\n' ' ')" && echo "$old" | xargs rm -rf; }
}

do_deploy() {
  local tag=$1
  from=$(running_tag)
  confirm "Deploy $tag over $from? The sites show their maintenance page for about a minute."
  save="$deploy_dir/$(date +%Y%m%d-%H%M%S)-$tag"
  mkdir -p "$save"
  cp -p .env docker-compose.yml "$save/"
  git rev-parse HEAD >"$save/commit"
  printf '%s\n' "$from" >"$save/tag"
  running_services >"$save/services"
  stopped=$(app_services | tr '\n' ' ')
  stage=stopped
  if [[ -n "$stopped" ]]; then
    log "stopping $stopped"
    # shellcheck disable=SC2086
    compose stop $stopped
  fi
  dump_database "$save/db.dump"

  stage=deploying
  git -c advice.detachedHead=false checkout --quiet "$tag"
  set_env_tag .env "$tag"
  compose up -d --wait db redis
  log "starting back: it runs the migrations"
  if ! compose up -d --wait back; then
    compose logs --tail 80 back >&2 || true
    die "back did not start"
  fi
  compose up -d --wait --remove-orphans
  check_health "$tag"
  stage=""
  prune_saves
  log "$tag deployed over $from. To undo: deploy/deploy.sh --rollback $save"
}

do_rollback() {
  local tag commit services current file
  save=${1%/}
  for file in db.dump .env commit tag services; do
    [[ -r "$save/$file" ]] || die "$save/$file: missing"
  done
  tag=$(cat "$save/tag")
  commit=$(cat "$save/commit")
  services=$(grep -vxE 'db|redis' "$save/services" | tr '\n' ' ' || true)
  [[ $tag =~ $tag_pattern ]] || die "$save/tag: '$tag' is not a release tag"
  git cat-file -e "$commit^{commit}" 2>/dev/null || die "$save/commit: unknown commit $commit"
  confirm "Back to $tag (commit ${commit:0:7}) and the database of $(date -r "$save/db.dump" '+%F %T'): everything written since is lost. Go on?"

  stage=rolling-back
  current=$(app_services | tr '\n' ' ')
  # shellcheck disable=SC2086
  [[ -z "$current" ]] || compose stop $current
  compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
  compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' \
    <"$save/db.dump"
  log "database restored from $save/db.dump"
  git -c advice.detachedHead=false checkout --quiet "$commit"
  cp -p "$save/.env" .env
  # A 1.x .env has no TAG: without this one, compose would start latest.
  export TAG=$tag
  compose up -d --wait db redis
  compose exec -T redis redis-cli FLUSHALL >/dev/null # the newer version's cache must not serve this one
  # shellcheck disable=SC2086
  compose up -d --wait --remove-orphans $services
  check_health "$tag"
  stage=""
  log "back to $tag"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case $1 in
      --prepare) mode=prepare ;;
      --rollback) mode=rollback ;;
      --yes | -y) assume_yes=1 ;;
      --env)
        [[ $# -ge 2 ]] || usage
        env_file=$(abs_path "$2")
        shift ;;
      -h | --help) usage 0 ;;
      -*) usage ;;
      *)
        [[ -z "$target" ]] || usage
        target=$1 ;;
    esac
    shift
  done
  [[ -n "$target" ]] || usage
  [[ "$env_file" = .env ]] || [[ "$mode" = prepare ]] || die "--env goes with --prepare only"
  [[ "$mode" != rollback ]] || target=$(abs_path "$target")
  [[ "$mode" = deploy ]] || args+=("--$mode")
  [[ "$assume_yes" = 0 ]] || args+=(--yes)
  [[ "$env_file" = .env ]] || args+=(--env "$env_file")
  args+=("$target")
}

main() {
  parse_args "$@"
  cd "$repo_dir"
  [[ -f docker-compose.yml ]] || die "$repo_dir: no docker-compose.yml"
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "$repo_dir is not a git clone"
  [[ "$mode" = prepare ]] || check_clean_tree
  [[ "$mode" = rollback ]] || fetch_tag "$target"
  if [[ -z "${QM_DEPLOY_COPY:-}" ]]; then
    if [[ "$mode" = rollback ]]; then run_from_copy ""; else run_from_copy "$target"; fi
  fi
  rm -f "$QM_DEPLOY_COPY" # bash keeps reading it from its open descriptor

  mkdir -p "$deploy_dir"
  chmod 700 "$deploy_dir"
  exec 9>"$deploy_dir/.lock"
  flock -n 9 || die "another deploy is running"
  case $mode in
    prepare) prepare "$target" "$env_file" ;;
    deploy)
      prepare "$target" .env
      do_deploy "$target" ;;
    rollback) do_rollback "$target" ;;
    *) usage ;;
  esac
}

main "$@"
