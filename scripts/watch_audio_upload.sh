#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
# Read-only: one line about the server every STEP seconds during a PAM audio upload.
# Ends early (exit 1) when the site fails twice in a row, or memory or disk runs short.
#   ssh yurastrus.dev 'bash -s 60 300' < scripts/watch_audio_upload.sh   [minutes, step]
END=$(($(date +%s) + ${1:-60} * 60)); STEP=${2:-300}; BAD=0
V=/mnt/HC_Volume_104588395; I=$V/pam_audio/inbox; L=/home/yura/logs/pam_audio_worker.log
echo "UTC   cpu% load1 mem_free_MB swap_MB disk_free_GB site_code site_s got_last_5min on_disk classified_batches failed_batches"
while [ "$(date +%s)" -lt "$END" ]; do
    IDLE=$(vmstat 10 2 | tail -1 | awk '{print $15}')
    SITE=$(curl -s -o /dev/null -m 30 -w '%{http_code} %{time_total}' http://127.0.0.1:8003/uk/pam)
    MEM=$(free -m | awk '/Mem/{print $7}'); SWAP=$(free -m | awk '/Swap/{print $3}')
    FREE=$(df -BG --output=avail $V | tail -1 | tr -dc 0-9)
    echo "$(date -u +%H:%M) $((100 - IDLE)) $(cut -d' ' -f1 /proc/loadavg) $MEM $SWAP $FREE $SITE $(find $I -name '*.flac' -mmin -5 | wc -l) $(find $I -name '*.flac' | wc -l) $(grep -c 'batch of' $L) $(grep 'batch of' $L | grep -vc ' 0 failed')"
    case $SITE in 2*|3*) BAD=0 ;; *) BAD=$((BAD + 1)) ;; esac
    if [ $BAD -ge 2 ] || [ "$MEM" -lt 400 ] || [ "$FREE" -lt 12 ]; then echo "ATTENTION: site, memory or disk"; exit 1; fi
    sleep "$STEP"
done
