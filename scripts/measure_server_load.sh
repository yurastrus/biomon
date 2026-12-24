#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-only
# Read-only snapshot of the server under load (e.g. during a PAM audio upload):
# CPU, memory, disk, response time of the site, heaviest processes, and what runs.
#   ssh yurastrus.dev 'bash -s' < scripts/measure_server_load.sh [seconds, default 50]
S=${1:-50}
date -u; uptime
echo "--- vmstat (r=running, wa=waiting for disk, id=idle)"; vmstat 5 $((S / 5)) &
for _ in $(seq $((S / 5))); do
    curl -s -o /dev/null -m 30 -w "%{time_total} " http://127.0.0.1:8003/uk/pam; sleep 4
done > /tmp/load_pam.$$ 
wait
echo "--- /uk/pam response, s"; cat /tmp/load_pam.$$; echo; rm -f /tmp/load_pam.$$
echo "--- memory, disk"; free -m; df -h / /mnt/HC_Volume_104588395
echo "--- top CPU"; ps -eo pcpu,rss,etimes,args --sort=-pcpu | cut -c1-130 | head -9
I=/mnt/HC_Volume_104588395/pam_audio/inbox
echo "--- audio inbox"; find $I -type f | wc -l; du -sh $I; echo "files in the last 5 min: $(find $I -type f -mmin -5 | wc -l)"
echo "--- audio worker log"; tail -4 /home/yura/logs/pam_audio_worker.log 2>/dev/null
echo "--- DeepFaune log"; tail -2 "/mnt/HC_Volume_104588395/biomon-ai/logs/batch-$(date +%F).log" 2>/dev/null
