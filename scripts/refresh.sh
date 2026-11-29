#!/usr/bin/env bash
# Refresh all data layers from real sources and publish them (GitHub Pages serves main).
#
#   scripts/refresh.sh          # one refresh
#   scripts/refresh.sh --loop   # refresh every REFRESH_MIN minutes (default 30), forever
#
# Steps: EUREF daily + near-real-time hourly RINEX -> ground/process.py -> air/build_timeseries.py
#        -> (fusion/impact if present) -> commit ONLY data files -> pull --rebase -> push.
# Any failing step is logged loudly and nothing is committed for that run (fail safe, RRT rule 4).
set -u
cd "$(dirname "$0")/.." || exit 1
PY=.venv/bin/python
LOG_DIR="$HOME/gnss-trust-lt-local"
REFRESH_MIN="${REFRESH_MIN:-30}"
DATA_FILES=(data/ground_stations.geojson data/ground_timeseries.json data/ground_events.json
            data/hex_grid.geojson data/air_timeseries.json data/footprints.json)

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }

ensure_collector() {
  # watchdog: the live ADS-B collector must always run (every lost minute is lost data)
  if ! pgrep -f "air/collect_live.py" > /dev/null; then
    log "!!! ADS-B collector NOT running — restarting it"
    nohup caffeinate -i "$PY" air/collect_live.py >> raw/adsb_live/collector.out 2>&1 &
  fi
  if ! pgrep -f "air/live_push.py" > /dev/null; then
    log "!!! live feed pusher NOT running — restarting it"
    nohup caffeinate -i "$PY" air/live_push.py --loop >> "$HOME/gnss-trust-lt-local/live_push.log" 2>&1 &
  fi
}

run_once() {
  log "=== refresh start"
  ensure_collector
  if ! $PY -u ground/download.py --days 2 --nrt > "$LOG_DIR/refresh_download.log" 2>&1; then
    log "!!! ground download FAILED — see $LOG_DIR/refresh_download.log (continuing with files on disk)"
  fi
  grep -E "hourly files|NO DATA|!" "$LOG_DIR/refresh_download.log" | tail -12
  if ! $PY ground/process.py > "$LOG_DIR/refresh_ground.log" 2>&1; then
    log "!!! ground/process.py FAILED — nothing committed"; tail -5 "$LOG_DIR/refresh_ground.log"; return 1
  fi
  grep -E "WROTE|TOP" "$LOG_DIR/refresh_ground.log"
  if ! $PY air/build_timeseries.py > "$LOG_DIR/refresh_air.log" 2>&1; then
    log "!!! air/build_timeseries.py FAILED — nothing committed"; tail -5 "$LOG_DIR/refresh_air.log"; return 1
  fi
  grep -E "polls|red|WROTE" "$LOG_DIR/refresh_air.log"
  # optional later stages (P4); a failure there must not block ground/air publishing
  # impact is static (land cover + population): build only when missing
  [ -f data/impact.json ] || steps_impact=impact/build_impact.py
  for step in ${steps_impact:-} air/tracks.py air/gpsjam.py ground/position.py fusion/fuse.py fusion/alerts.py; do
    if [ -f "$step" ]; then
      if $PY "$step" > "$LOG_DIR/refresh_$(basename "$step" .py).log" 2>&1; then
        log "ok $step"
      else
        log "!!! $step FAILED — its output is not updated this run"
      fi
    fi
  done
  if ! $PY scripts/validate_data.py > "$LOG_DIR/refresh_validate.log" 2>&1; then
    log "!!! data validation FAILED — NOT publishing; restoring last published data"
    grep ERROR "$LOG_DIR/refresh_validate.log" | head -5
    git checkout -- data/ 2>/dev/null
    return 1
  fi
  grep -E "WARN|validate_data" "$LOG_DIR/refresh_validate.log"
  local files=("${DATA_FILES[@]}")
  for f in data/events.json data/impact.json data/key_sites.geojson data/gpsjam_daily.json data/validation.json \
           data/alerts.rss data/alerts data/api data/position_check.json data/aircraft_tracks.json data/tracks; do [ -e "$f" ] && files+=("$f"); done
  git add -A -- "${files[@]}"
  if git diff --cached --quiet -- "${files[@]}"; then
    log "no data change — nothing to publish"; return 0
  fi
  local stamp; stamp=$(date -u +%Y-%m-%dT%H:%MZ)
  if ! git commit -q -m "Data refresh $stamp (ground EUREF nrt + live ADS-B)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -- "${files[@]}"; then
    log "!!! git commit FAILED (another git operation running?) — will retry next run"; return 1
  fi
  if git pull -q --rebase --autostash && git push -q; then
    log "published $(git rev-parse --short HEAD)"
  else
    log "!!! git push FAILED — commit kept locally, will push next run"
  fi
}

if [ "${1:-}" = "--loop" ]; then
  log "refresh loop every $REFRESH_MIN min (pid $$)"
  while true; do
    run_once
    sleep $((REFRESH_MIN * 60))
  done
else
  run_once
fi
