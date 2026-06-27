#!/bin/bash
# Neurostore auto-ingestion daemon
# Runs daily_ingest.py once per day at ~02:00
#
# Usage:
#   nohup bash scripts/auto_ingest_daemon.sh &
#   # or:
#   bash scripts/auto_ingest_daemon.sh start   # run in background
#   bash scripts/auto_ingest_daemon.sh stop    # stop daemon

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PID_FILE="$PROJECT_DIR/logs/auto_ingest.pid"
LOG_FILE="$PROJECT_DIR/logs/daemon.log"
CONDA_ENV="neurostore_env"
CONDA_BASE="/AMAX/cuihe_lab/share_rw/anaconda3"
RUN_HOUR=2  # Run at 2 AM

mkdir -p "$PROJECT_DIR/logs"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG_FILE"
}

start_daemon() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Daemon already running (PID $(cat "$PID_FILE"))"
        exit 1
    fi

    nohup bash "$0" run >> "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "Daemon started (PID $!), log: $LOG_FILE"
}

stop_daemon() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if kill -0 "$PID" 2>/dev/null; then
            kill "$PID"
            rm -f "$PID_FILE"
            echo "Daemon stopped (PID $PID)"
        else
            rm -f "$PID_FILE"
            echo "Daemon not running (stale PID file removed)"
        fi
    else
        echo "No PID file found"
    fi
}

run_loop() {
    log "Daemon started"
    trap 'log "Daemon stopped"; rm -f "$PID_FILE"; exit 0' SIGTERM SIGINT

    while true; do
        CURRENT_HOUR=$(date +%H | sed 's/^0//')
        if [ "$CURRENT_HOUR" -eq "$RUN_HOUR" ]; then
            log "Starting daily ingestion..."
            source "$CONDA_BASE/bin/activate" "$CONDA_ENV"
            cd "$PROJECT_DIR"
            python scripts/daily_ingest.py 2>&1 | while read -r line; do log "$line"; done
            log "Daily ingestion finished"
            # Sleep 23 hours to avoid re-triggering in the same hour
            sleep 82800
        else
            # Check every 30 minutes
            sleep 1800
        fi
    done
}

case "${1:-}" in
    start)  start_daemon ;;
    stop)   stop_daemon ;;
    run)    run_loop ;;
    *)
        # Direct execution (e.g., via nohup)
        run_loop
        ;;
esac
