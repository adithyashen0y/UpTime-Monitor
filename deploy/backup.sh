#!/bin/bash
# Back up the SQLite DB to S3. Run on the EC2 instance as the ubuntu user.
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin:/snap/bin

BUCKET=your-bucket-name   # change this to your bucket
cd /home/ubuntu/UpTime-Monitor

docker compose exec -T web python -c "import sqlite3; s=sqlite3.connect('/data/uptime.db'); d=sqlite3.connect('/data/backup.db'); s.backup(d); d.close(); s.close()"
docker compose cp web:/data/backup.db /tmp/uptime-backup.db
aws s3 cp /tmp/uptime-backup.db "s3://$BUCKET/backups/uptime-$(date +%F-%H%M).db"
rm /tmp/uptime-backup.db
echo "$(date) backup OK"
