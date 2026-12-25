# SPDX-License-Identifier: AGPL-3.0-only
import os
from datetime import timedelta
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))

load_dotenv(os.path.join(basedir, '.env'))

class Config:
    """Base application configuration."""
    # Server-side PAM audio (see app/pam/README.md). Unset = defaults in the module.
    PAM_AUDIO_PATH = os.environ.get('PAM_AUDIO_PATH')
    PAM_BIRDNET_PYTHON = os.environ.get('PAM_BIRDNET_PYTHON')
    PAM_FROGNET_MODEL = os.environ.get('PAM_FROGNET_MODEL')      # .tflite with its _Labels.txt beside it
    PAM_BIRDNET_WORKERS = int(os.environ.get('PAM_BIRDNET_WORKERS', '2'))
    # Nightly `flask pam-cleanup-segments`: days since a completed segment's last vote before
    # its audio is deleted (0 = at the next nightly run, NOT disabled), as CLEANUP_DAYS for CT.
    PAM_SEGMENT_CLEANUP_DAYS = int(os.environ.get('PAM_SEGMENT_CLEANUP_DAYS', '1'))
    # Fail-fast: missing SECRET_KEY raises KeyError on startup.
    # Fallback to a known key removed (SEC-002): better an explicit crash than
    # a silent start with a key that is visible in git history.
    SECRET_KEY = os.environ['SECRET_KEY']

    # Falls back to a local app.db if DATABASE_URL is not set.
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'app.db')
    
    PAM_DATABASE_URI = os.environ.get('PAM_DATABASE_URL')
    CT_DATABASE_URI = os.environ.get('CT_DATABASE_URL')
    GEODATA_DATABASE_URI = os.environ.get('GEODATA_DATABASE_URI')
    # SDM (Species Distribution Models) — separate sdm_db shared by camera_traps and PAM.
    SDM_DATABASE_URI = os.environ.get('SDM_DATABASE_URL')

    # Google Earth Engine for SDM predictors (DEM, land cover, NDVI, …).
    # Service-account key (JSON) — shared with myproject.
    GEE_SERVICE_ACCOUNT_KEY = os.environ.get('GEE_SERVICE_ACCOUNT_KEY')
    GEE_PROJECT_ID = os.environ.get('GEE_PROJECT_ID')

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }

    # Camera traps module configuration
    CAMERA_TRAP_CONFIG = {
        'MAX_FILE_SIZE': 10 * 1024 * 1024,  # 10MB
        'THUMBNAIL_SIZE': (960, 960),
        'SERIES_TIME_WINDOW': 60,  # seconds; grouping window for series detection
        'ALLOWED_EXTENSIONS': {'jpg', 'jpeg'},
        'MIN_IDENTIFICATIONS': 1,  # floor of people per closed series; 1 lets the weighted rule close on one very reliable person + DeepFaune (the majority fallback still needs 2)
        # Weighted closing rule (2026-11-23, app/camera_traps/consensus.py):
        # person's vote = confirmed / (n + 1) on that species, DeepFaune adds
        # AI_VOTE_FACTOR x score to a species a person named; close when the
        # leader is ahead by >= WEIGHTED_CONSENSUS_THRESHOLD. 'majority' = the
        # earlier rule (also used automatically while verifier_species_weights
        # is missing or empty). Records rebuild in the background when older
        # than VERIFIER_WEIGHTS_MAX_AGE_HOURS.
        'CONSENSUS_MODE': 'weighted',
        # Fallback only: the value in force is set on /admin/verifier-weights and kept in
        # ct_db.ct_settings. 1.5 (always two people) applies while that is missing.
        'WEIGHTED_CONSENSUS_THRESHOLD': 1.5,
        'AI_VOTE_FACTOR': 0.5,
        'VERIFIER_WEIGHTS_MAX_AGE_HOURS': 24,
        # weight = confirmed / (n + k); 10 keeps newcomers newcomers longer (owner, 2026-11-23)
        'VERIFIER_EXPERIENCE_K': 10,
        'CLEANUP_DAYS': 1,  # days since the series' last identification before its photos are archived (0 = at the next nightly run, NOT disabled); 1 leaves a day to correct a vote
        'STALE_BATCH_HOURS': 0,  # age threshold for cleaning up failed batches (0 = immediately; active batches protected by probe)
        'ACTIVE_PROBE_SECONDS': 10,  # observation window for processed_files to detect active batches
        'CLEANUP_LOG_RETENTION_DAYS': 90,  # days to retain cleanup_log entries; pruned on analyze

        # ── Coverage calendar (#38) ──
        # Max gap (days) between adjacent photo dates in fallback mode
        # (for locations/deployments without start/end dates): gap ≤ N is treated as
        # continuous coverage (camera was up; animals simply weren't passing by).
        'COVERAGE_MAX_GAP_DAYS': 15,
        # "Good" threshold (green) in daily photo count for the coverage gradient/legend.
        'COVERAGE_GOOD_PHOTOS': 1,

        # ── Default scope for the Institution / Ecoregion filter (#49) ──
        # Applied when the URL has no ?scope=... :
        #   ''                   → no institution pre-selected = all accessible data (default);
        #   'ecoregion:Roztochia' → default ecoregion (only when accessible to the user; otherwise all);
        #   'institution:<id>'   → specific institution.
        # Resolved in resolve_scope() (dashboard, contributors).
        # Default value imposes nothing.
        'CT_DEFAULT_SCOPE': '',

        # Max aggregation window (minutes) for CT export «location + independence interval» (#36).
        # Raise above 60 if needed; both UI and backend validate against this value.
        'EXPORT_MAX_AGG_MINUTES': 60,

        # ── AI runner (DeepFaune or other classifier) ──
        # Separate process with its own venv. Flask only reads predictions from
        # ai_predictions and writes jobs to ai_run_queue (for the admin button).
        # All keys here can be overridden via the corresponding AI_RUNNER_*
        # env vars in .env.
        'AI_RUNNER': {
            # Global feature flag. False: /identify filter is greyed out,
            # admin button hidden. Set False in .env on dev machines without a worker.
            'ENABLED':       os.environ.get('AI_RUNNER_ENABLED', 'true').lower() in ['true', '1', 'on'],

            # Observations processed per run (nightly cron and manual admin button).
            'MAX_PER_RUN':   int(os.environ.get('AI_RUNNER_MAX_PER_RUN', '200')),

            # Confidence threshold for prediction_label/prediction_score.
            # top1_label is always stored; threshold determines whether prediction_species_id is set.
            'THRESHOLD':     float(os.environ.get('AI_RUNNER_THRESHOLD', '0.8')),

            # Server paths for the worker (outside /var/www/biomon).
            # Kept in /opt to isolate the torch venv from the main one.
            'WORKER_PYTHON': os.environ.get('AI_RUNNER_WORKER_PYTHON', '/opt/biomon-ai/venv/bin/python'),
            'WORKER_PATH':   os.environ.get('AI_RUNNER_WORKER_PATH',   '/opt/biomon-ai'),

            # Model currently used by the worker (written to ai_models).
            # Changing this causes new predictions to be tracked under the new model_id.
            # Old predictions from the previous model remain in DB for metrics.
            'MODEL_NAME':    os.environ.get('AI_RUNNER_MODEL_NAME',    'DeepFaune'),
            'MODEL_VERSION': os.environ.get('AI_RUNNER_MODEL_VERSION', '1.4.1'),
        },
    }

    PAM_MAX_UPLOAD_SIZE = 1000 * 1024 * 1024  # 500 MB for ZIP archives
    # Deployment photos of service visits (CT and PAM), one folder per module
    # under this root: <root>/camera_traps, <root>/pam. Unset: each module puts
    # the root next to its own data folder (<volume>/deployment_photos).
    DEPLOYMENT_PHOTOS_PATH = os.environ.get('DEPLOYMENT_PHOTOS_PATH')
    PAM_ALLOWED_AUDIO_EXTENSIONS = {'.wav'}

    MAIL_SERVER = os.environ.get('MAIL_SERVER')
    MAIL_PORT = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() in ['true', 'on', '1']
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER')

    # Telegram notifications — reuses the server's state-alert bot.
    # Token/chat kept in .env only (never committed); empty = notifications disabled.
    TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')
    TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')
    # Discord incoming webhooks (per channel): #server = technical events,
    # #biomon = messages written by humans on the site. See app/utils/notifications.py
    DISCORD_WEBHOOK_SERVER = os.environ.get('DISCORD_WEBHOOK_SERVER')
    DISCORD_WEBHOOK_BIOMON = os.environ.get('DISCORD_WEBHOOK_BIOMON')

    # Google reCAPTCHA v2 keys for the public contact form.
    RECAPTCHA_PUBLIC_KEY = os.environ.get('RECAPTCHA_PUBLIC_KEY')
    RECAPTCHA_PRIVATE_KEY = os.environ.get('RECAPTCHA_PRIVATE_KEY')

    # Public site URL (used in email links)
    SITE_URL = os.environ.get('SITE_URL', 'http://localhost:5000')

    # Where notifications about new registrations go (Telegram is used too).
    ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL')

    # How long an email-confirmation link stays valid (seconds).
    EMAIL_CONFIRM_TOKEN_MAX_AGE = int(os.environ.get('EMAIL_CONFIRM_TOKEN_MAX_AGE') or 86400)

    # Self-registered accounts that never confirmed their address are deleted
    # after this many days by `flask purge-unconfirmed`.
    UNCONFIRMED_ACCOUNT_MAX_AGE_DAYS = int(
        os.environ.get('UNCONFIRMED_ACCOUNT_MAX_AGE_DAYS') or 7)

    # Root log level (app/logging_setup.py). INFO keeps audit lines (logins,
    # admin changes, verifications) that the old implicit WARNING dropped.
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')

    LANGUAGES = {'en': 'English', 'uk': 'Українська'}
    BABEL_DEFAULT_LOCALE = 'uk'
    BABEL_DEFAULT_TIMEZONE = 'Europe/Kiev'
    BABEL_TRANSLATION_DIRECTORIES = os.path.join(basedir, 'translations')

    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    # The CSRF token lives as long as the session instead of Flask-WTF's default
    # 60 minutes: a verifier who left /identify open for an hour could not save
    # the answer (03.11.2026). The token is still bound to the session.
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    # "Remember me" on the login form (ticked by default). The session cookie
    # above has no expiry, so mobile browsers lose it whenever they evict a
    # backgrounded tab; this cookie survives that (10.12.2026). Deactivated
    # accounts are still dropped by the user_loader on the next request.
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'

    # Signed agreements (app/agreements, legal/README.md). Rights in an
    # institution wait until the person has signed the agreement for it; rights
    # that existed at launch are grandfathered by scripts/init_agreements.py.
    AGREEMENTS_ENFORCED = os.environ.get('AGREEMENTS_ENFORCED', 'true').lower() != 'false'
    # Every signed-in user must accept the terms of use before using the site.
    # Off until the owner switches it on in .env (the texts must be on the site).
    TERMS_ACCEPTANCE_REQUIRED = os.environ.get('TERMS_ACCEPTANCE_REQUIRED', 'false').lower() == 'true'

    # Password policy (#27): minimum length for NEW passwords (admin create/edit forms).
    # Complexity (letters+digits) is enforced by form validators.
    PASSWORD_MIN_LENGTH = 8

    # ── Second-tier backup: per-institution CSV of camera-trap data ───────────
    # Runs from `flask ct-csv-backup`, normally called by full_backup.sh just
    # before it rsyncs the backup root to Google Drive. See app/backup/.
    #
    # ROOT points at the same directory that holds the SQL dumps, so the CSVs
    # land in a third folder next to postgres/ and geoserver/ and travel to
    # Drive on the existing rclone sync — no second upload, no extra credentials.
    #
    # KEEP_VERSIONS is a count, not an age: full_backup.sh prunes dumps with
    # `find -mtime +RETENTION_DAYS`, which cannot express "keep the last two"
    # for a file that is only rewritten when the data actually changes. An
    # unchanged park would lose its only CSV after a day of quiet.
    #
    # EXPORT_MODE / FILTER_TYPE mirror the two selects on the data-export page.
    # 'human_ai' keeps consensus rows, every competing identification of an
    # unresolved series, and the AI prediction for series no human has touched.
    # 'species_only' drops the negative-id pseudo-species (empty, vehicle,
    # Homo sapiens, not identifiable, …): machine labels for frames with no
    # animal, which outnumber the real rows several times over and are in the
    # SQL dump anyway. Set FILTER_TYPE='all' to keep them.
    CT_CSV_BACKUP = {
        'ROOT': os.environ.get('BACKUP_ROOT', '/home/yura/backups') + '/phototraps_data',
        'KEEP_VERSIONS': int(os.environ.get('BACKUP_KEEP_VERSIONS') or 2),
        'EXPORT_MODE': os.environ.get('CT_CSV_BACKUP_EXPORT_MODE', 'human_ai'),
        'FILTER_TYPE': os.environ.get('CT_CSV_BACKUP_FILTER_TYPE', 'species_only'),
        'STORAGES': [
            {'type': 'local',
             'enabled': True,
             'root': os.environ.get('BACKUP_ROOT', '/home/yura/backups') + '/phototraps_data'},
            # Direct upload to a remote that the backup-root sync does not cover.
            # Enable by setting CT_CSV_BACKUP_REMOTE (e.g. 'nextcloud:biomon/ct').
            {'type': 'rclone',
             'enabled': bool(os.environ.get('CT_CSV_BACKUP_REMOTE')),
             'remote': os.environ.get('CT_CSV_BACKUP_REMOTE', ''),
             'config': os.environ.get('RCLONE_CONFIG',
                                      '/home/yura/.config/rclone/rclone.conf')},
        ],
    }

    @staticmethod
    def init_app(app):
        """No-op hook for environment-specific setup."""
        pass

class DevelopmentConfig(Config):
    DEBUG = True
    GEOSERVER_URL = os.environ.get('GEOSERVER_URL') or 'http://localhost:8080/geoserver'
    CAMERA_TRAP_CONFIG = Config.CAMERA_TRAP_CONFIG.copy()
    CAMERA_TRAP_CONFIG.update({
        'UPLOAD_PATH': os.path.join(basedir, 'camera_trap_data')
    })
    PAM_UPLOAD_PATH = os.path.join(basedir, 'pam_data_import/segments')

class ProductionConfig(Config):
    DEBUG = False
    # SEC Phase 3 (#25): session cookies over HTTPS only — prevents session
    # hijacking on open Wi-Fi. biomon.app uses HTTPS (nginx HTTP→HTTPS redirect).
    # Base Config leaves SECURE=False for dev/test over plain HTTP.
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'Lax'   # explicit (inherited from Config)
    REMEMBER_COOKIE_SECURE = True     # for Flask-Login remember-me cookies
    GEOSERVER_URL = '/geoserver'
    CAMERA_TRAP_CONFIG = Config.CAMERA_TRAP_CONFIG.copy()
    CAMERA_TRAP_CONFIG.update({
        'UPLOAD_PATH': os.environ.get('CAMERA_TRAP_UPLOAD_PATH')
    })
    PAM_UPLOAD_PATH = os.environ.get('PAM_UPLOAD_PATH')


class TestingConfig(Config):
    """Configuration for automated tests."""
    TESTING = True
    DEBUG = True
    WTF_CSRF_ENABLED = False

    # config.py load_dotenv()s the real .env, so MAIL_SERVER is set during the
    # test run and nothing suppressed delivery: any code path that reaches
    # send_email() without being patched would spawn its delivery thread and
    # talk to the PRODUCTION mail server — possibly delivering real mail to
    # whatever address a fixture invented. Tests that care about mail assert at
    # the send_email() boundary instead (see tests/test_registration.py), so
    # unsetting the server here costs nothing and closes the hole.
    MAIL_SERVER = None
    MAIL_SUPPRESS_SEND = True

    # Same reasoning as MAIL_SERVER: the inherited config points at the real
    # server backup root, and a test that ran the exporter unpatched would write
    # into it. Tests pass their own tmp_path-based storage config instead.
    CT_CSV_BACKUP = {'ROOT': None, 'KEEP_VERSIONS': 2, 'STORAGES': []}

    # Existing tests build users with institution rights and no signatures;
    # tests of the agreements switch these on themselves.
    AGREEMENTS_ENFORCED = False
    TERMS_ACCEPTANCE_REQUIRED = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': ProductionConfig
}