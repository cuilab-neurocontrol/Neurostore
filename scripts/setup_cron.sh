#!/bin/bash
# Setup daily cron job for neurostore auto-ingestion on ComputeA6000.
#
# Usage:
#   bash setup_cron.sh          # install cron job (daily 2:00 AM)
#   bash setup_cron.sh remove   # remove cron job
#   bash setup_cron.sh status   # show current cron entries

CONDA_ACTIVATE="source /AMAX/cuihe_lab/share_rw/anaconda3/bin/activate neurostore_env"
SCRIPT_DIR="/AMAX/cuihe_lab/share_rw/neurostore/scripts"
LOG_DIR="/AMAX/cuihe_lab/share_rw/neurostore/logs"
CRON_TAG="# neurostore-daily-ingest"

CRON_LINE="0 2 * * * bash -c '${CONDA_ACTIVATE} && python ${SCRIPT_DIR}/daily_ingest.py >> ${LOG_DIR}/cron.log 2>&1' ${CRON_TAG}"

case "${1:-install}" in
    install)
        # Remove old entry if exists, then add new one
        (crontab -l 2>/dev/null | grep -v "${CRON_TAG}"; echo "${CRON_LINE}") | crontab -
        echo "Cron job installed: daily at 02:00"
        echo "Logs: ${LOG_DIR}/"
        echo ""
        echo "Verify with: crontab -l | grep neurostore"
        ;;
    remove)
        crontab -l 2>/dev/null | grep -v "${CRON_TAG}" | crontab -
        echo "Cron job removed."
        ;;
    status)
        echo "Current neurostore cron entries:"
        crontab -l 2>/dev/null | grep neurostore || echo "  (none)"
        ;;
    *)
        echo "Usage: $0 [install|remove|status]"
        exit 1
        ;;
esac
