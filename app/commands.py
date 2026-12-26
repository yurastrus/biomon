# SPDX-License-Identifier: AGPL-3.0-only
"""Flask CLI commands for administrative tasks.

Registration: called from app/__init__.py via register_commands(app).
"""
import os
import sys
from pathlib import Path

import click


def register_commands(app):

    @app.cli.command('send-id-reminders')
    @click.option('--dry-run', is_flag=True, help='Count and report, send nothing.')
    def send_id_reminders(dry_run):
        """Send weekly email reminders about unidentified observation series.

        Usage:
            flask send-id-reminders [--dry-run]

        Cron schedule (every Monday at 09:00):
            0 9 * * 1 cd /var/www/biomon && venv/bin/flask send-id-reminders >> /var/log/biomon_reminders.log 2>&1
        """
        from app.camera_traps.notifications import send_identification_reminders
        click.echo("Checking unidentified series and sending reminders...")
        sent, skipped = send_identification_reminders(dry_run=dry_run)
        verb = 'would be sent' if dry_run else 'sent'
        click.echo(f"Done: {sent} emails {verb}, {skipped} users skipped (no series).")

    @app.cli.command('send-pam-reminders')
    @click.option('--dry-run', is_flag=True, help='Count and report, send nothing.')
    @click.option('--only', 'only', multiple=True, metavar='USERNAME',
                  help='Send only to this user (repeatable); role and threshold '
                       'are not checked. For a test letter.')
    def send_pam_reminders(dry_run, only):
        """Send weekly email reminders about PAM segments waiting for verification.

        Usage:
            flask send-pam-reminders [--dry-run] [--only USERNAME]

        Cron schedule (every Tuesday at 09:00; Monday is the camera-trap
        reminder, split to stay within the daily mail limit):
            0 9 * * 2 cd /var/www/biomon && venv/bin/flask send-pam-reminders >> /home/yura/logs/pam_reminders.log 2>&1
        """
        from datetime import datetime
        from app.pam.notifications import send_pam_verification_reminders
        click.echo(f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC: PAM reminders"
                   f"{' (dry run)' if dry_run else ''}")
        sent, skipped = send_pam_verification_reminders(
            dry_run=dry_run, only=list(only) or None, echo=click.echo)
        verb = 'would be sent' if dry_run else 'sent'
        click.echo(f"Done: {sent} emails {verb}, {skipped} users skipped.")

    @app.cli.command('pam-audio-worker')
    @click.option('--max-files', type=int, default=None, help='Stop after this many files.')
    def pam_audio_worker(max_files):
        """Classify queued PAM audio with BirdNET (server-side processing).

        Takes the files uploaded on /pam/admin/audio, runs BirdNET, writes recordings
        and detections. One worker at a time; it waits while the DeepFaune batch runs.

        Cron (config PAM_BIRDNET_PYTHON points at the venv with birdnet-analyzer):
            */10 * * * * cd /var/www/biomon && venv/bin/flask pam-audio-worker >> /home/yura/logs/pam_audio_worker.log 2>&1
        """
        from datetime import datetime
        from app.pam import audio_worker
        from app.pam.utils import get_pam_db_connection
        conn = get_pam_db_connection()
        try:
            summary = audio_worker.run_once(
                app, conn, max_files=max_files,
                log=lambda m: click.echo(f"{datetime.utcnow():%H:%M:%S} {m}"))
        finally:
            conn.close()
        click.echo(f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC: {summary['done']} done, "
                   f"{summary['failed']} failed"
                   f"{', skipped: ' + summary['skipped_reason'] if summary['skipped_reason'] else ''}")

    @app.cli.command('upload-notices')
    @click.option('--dry-run', is_flag=True, help='Print the messages, send and remember nothing.')
    @click.option('--since-hours', type=click.IntRange(min=1), default=None,
                  help='With --dry-run: uploads of the last hours, reported or not.')
    def upload_notices(dry_run, since_hours):
        """Tell the admin (Telegram, Discord) about finished photo and audio uploads.

        Cron:
            7-59/15 * * * * cd /var/www/biomon && venv/bin/flask upload-notices >> /home/yura/logs/upload_notices.log 2>&1
        """
        if since_hours and not dry_run:
            raise click.UsageError('--since-hours works only with --dry-run')
        from app.camera_traps.database import get_ct_engine
        from app.pam.utils import get_pam_db_connection
        from app.utils import upload_notices as notices
        notices.run(lambda: get_ct_engine().connect(), get_pam_db_connection,
                    dry_run=dry_run, since_hours=since_hours, echo=click.echo)

    @app.cli.command('pam-cleanup-segments')
    @click.option('--dry-run', is_flag=True, help='Count, delete nothing.')
    @click.option('--days', type=click.IntRange(min=0), default=None,
                  help='Age of the last vote in days (default: PAM_SEGMENT_CLEANUP_DAYS).')
    def pam_cleanup_segments(dry_run, days):
        """Delete audio and spectrograms of PAM segments that reached consensus.

        Only segments whose last vote is older than PAM_SEGMENT_CLEANUP_DAYS;
        segments flagged for re-review keep their files.

        Cron (nightly at 20:50, between the camera-trap cleanups):
            50 20 * * * cd /var/www/biomon && venv/bin/flask pam-cleanup-segments >> /home/yura/logs/pam_segment_cleanup.log 2>&1
        """
        from datetime import datetime
        from app.pam.pam_evaluation_utils import cleanup_completed_verifications
        if days is None:
            days = app.config.get('PAM_SEGMENT_CLEANUP_DAYS', 1)
        result = cleanup_completed_verifications(min_age_days=days, dry_run=dry_run)
        stamp = f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC"
        if not result['success']:
            raise click.ClickException(f"{stamp}: {result['error']}")
        click.echo(f"{stamp}: {result['deleted_files']} segments"
                   f"{' would be' if dry_run else ''} archived, "
                   f"{result['deleted_spectrograms']} spectrograms, "
                   f"{result['deleted_size_mb']} MB, "
                   f"{result['missing_files']} without a file, "
                   f"{len(result['errors'])} errors{' (dry run)' if dry_run else ''}")
        for error in result['errors']:
            click.echo(f"  {error}")
        if result['errors']:
            raise SystemExit(1)

    @app.cli.command('agreement-windows')
    @click.option('--dry-run', is_flag=True, help='Report, change nothing.')
    def agreement_windows(dry_run):
        """Open and close signing windows of every user (app/agreements).

        A right left unsigned past its deadline is withdrawn. The site also does
        this when the person signs in or the admin opens the user list; the daily
        run catches people who do neither.

        Cron (daily at 04:10):
            10 4 * * * cd /var/www/biomon && venv/bin/flask agreement-windows >> /home/yura/logs/agreement_windows.log 2>&1
        """
        from datetime import datetime
        from app.agreements import core
        from app.extensions import db
        from app.models import User
        users = User.query.all()
        withdrawn = core.sync_windows(users)
        if dry_run:
            db.session.rollback()
        else:
            db.session.commit()
        click.echo(f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC: {len(users)} users, "
                   f"rights withdrawn {withdrawn}{' (dry run)' if dry_run else ''}")

    @app.cli.command('purge-unconfirmed')
    @click.option('--days', default=None, type=int,
                  help='Age threshold in days (default: UNCONFIRMED_ACCOUNT_MAX_AGE_DAYS).')
    @click.option('--dry-run', is_flag=True, help='Only report what would be deleted.')
    def purge_unconfirmed(days, dry_run):
        """Delete self-registered accounts that never confirmed their email.

        Usage:
            flask purge-unconfirmed [--days 7] [--dry-run]

        Cron schedule (daily at 04:30):
            30 4 * * * cd /var/www/biomon && venv/bin/flask purge-unconfirmed >> /var/log/biomon_purge.log 2>&1
        """
        from datetime import datetime, timedelta
        from app.models import User
        from app.utils.registration import purge_unconfirmed_users

        max_age = days if days is not None else app.config['UNCONFIRMED_ACCOUNT_MAX_AGE_DAYS']
        if dry_run:
            cutoff = datetime.utcnow() - timedelta(days=max_age)
            stale = User.query.filter(
                User.self_registered.is_(True),
                User.email_confirmed_at.is_(None),
                User.created_at < cutoff,
            ).all()
            for u in stale:
                click.echo(f"would delete: {u.username} <{u.email}> created {u.created_at}")
            click.echo(f"{len(stale)} account(s) would be deleted (older than {max_age} d).")
            return
        deleted = purge_unconfirmed_users(max_age_days=max_age)
        click.echo(f"Deleted {deleted} unconfirmed account(s) older than {max_age} days.")

    @app.cli.command('ct-csv-backup')
    @click.option('--keep', default=None, type=int,
                  help='How many versions of each file to retain (default: CT_CSV_BACKUP.KEEP_VERSIONS).')
    @click.option('--dry-run', is_flag=True,
                  help='Query and hash, but write nothing anywhere.')
    @click.option('--institution', 'institutions', multiple=True,
                  help='Restrict to these institution codes (repeatable).')
    def ct_csv_backup(keep, dry_run, institutions):
        """Export camera-trap data to per-institution CSV backups.

        Second tier on top of the nightly SQL dumps: the same table the
        data-export page serves, one file per institution, written next to the
        dumps and carried to Google Drive by the existing rclone sync.
        A park whose data did not change is skipped (content hash).

        Usage:
            flask ct-csv-backup [--dry-run] [--keep 2] [--institution RSNR]

        Called from /usr/local/bin/full_backup.sh before the rclone step; see
        deploy/ct_csv_backup.sh.
        """
        from app.backup.ct_csv import run_backup

        results = run_backup(app.config['CT_CSV_BACKUP'], keep=keep, dry_run=dry_run,
                             only_codes=list(institutions) or None)
        if not results:
            click.echo('No institutions with camera-trap locations found.')
            return

        written = unchanged = failed = 0
        for r in results:
            if r.errors:
                failed += 1
                click.echo(f'  ✗ {r.code}: {"; ".join(r.errors)}')
            elif r.skipped_unchanged and not r.locations:
                unchanged += 1
                click.echo(f'  = {r.code}: unchanged ({r.row_count} rows)')
            elif r.locations:
                written += 1
                click.echo(f'  ✓ {r.code}: {r.row_count} rows → {", ".join(r.locations)}')
            else:
                click.echo(f'  · {r.code}: nothing to export')
        click.echo(f'Done: {written} written, {unchanged} unchanged, {failed} failed.')
        if failed:
            raise SystemExit(1)

    # ──────────────────────────────────────────────────────────────
    # SDM CLI commands (flask sdm check / build-grid / ...)
    # ──────────────────────────────────────────────────────────────
    #
    # shared-sdm is attached as a git submodule at app/sdm/, just like
    # app/camera_traps/ (shared-ct) and app/pam/ (shared-pam).
    #
    # app/sdm/__init__.py adds itself to sys.path when the blueprint is
    # imported, but commands.py may run before that (in flask CLI) —
    # so we duplicate the path insertion here for safety.
    _shared_sdm_root = Path(__file__).resolve().parent / "sdm"
    if _shared_sdm_root.is_dir() and str(_shared_sdm_root) not in sys.path:
        sys.path.insert(0, str(_shared_sdm_root))

    try:
        from adapters.biomon_cli import register as register_sdm_cli
        register_sdm_cli(app)
    except ImportError as e:
        # Don't crash the entire app if shared-sdm is not available yet.
        app.logger.warning(
            "SDM CLI not registered (%s). "
            "Check that shared-sdm is located next to biomon.",
            e,
        )
