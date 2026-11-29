#!/bin/bash
# Mrunal Printers - PostgreSQL Automated Backup Script
# Runs every 2 hours via cron on DB server (192.168.29.23)
# Cron: 0 */2 * * * /home/bavision/backup_db.sh >> /home/bavision/mrunal_backups/cron.log 2>&1

DB_CONTAINER="dploy2-mrunal-printers-postgres"
DB_NAME="murnal_printers"
DB_USER="saurabhk"
# Password comes from the environment, e.g. DB_PASSWORD=... in the cron entry.
DB_PASSWORD="${DB_PASSWORD:?DB_PASSWORD is not set}"

BACKUP_DIR="/home/bavision/mrunal_backups"
MAX_BACKUPS=36  # Keep last 36 backups (3 days worth)

mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="$BACKUP_DIR/murnal_printers_${TIMESTAMP}.sql.gz"
LOG_FILE="$BACKUP_DIR/backup.log"

echo "[$(date "+%Y-%m-%d %H:%M:%S")] Starting backup..." >> "$LOG_FILE"

docker exec -e PGPASSWORD="$DB_PASSWORD" "$DB_CONTAINER" \
    pg_dump -U "$DB_USER" -d "$DB_NAME" --no-owner --no-privileges --clean --if-exists \
    2>> "$LOG_FILE" | gzip > "$BACKUP_FILE"

DUMP_EXIT=${PIPESTATUS[0]}

if [ $DUMP_EXIT -eq 0 ] && [ -s "$BACKUP_FILE" ]; then
    SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    echo "[$(date "+%Y-%m-%d %H:%M:%S")] SUCCESS: $BACKUP_FILE ($SIZE)" >> "$LOG_FILE"
else
    echo "[$(date "+%Y-%m-%d %H:%M:%S")] FAILED: exit code $DUMP_EXIT" >> "$LOG_FILE"
    rm -f "$BACKUP_FILE"
fi

# Cleanup old backups
BACKUP_COUNT=$(ls -1 "$BACKUP_DIR"/murnal_printers_*.sql.gz 2>/dev/null | wc -l)
if [ "$BACKUP_COUNT" -gt "$MAX_BACKUPS" ]; then
    DELETE_COUNT=$((BACKUP_COUNT - MAX_BACKUPS))
    ls -1t "$BACKUP_DIR"/murnal_printers_*.sql.gz | tail -n "$DELETE_COUNT" | xargs rm -f
    echo "[$(date "+%Y-%m-%d %H:%M:%S")] Cleaned up $DELETE_COUNT old backup(s)" >> "$LOG_FILE"
fi
