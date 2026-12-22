import environ
from pathlib import Path
from datetime import timedelta
from celery.schedules import crontab
from .secret_configuration import require_env


env = environ.Env()

BASE_DIR = Path(__file__).resolve().parent.parent.parent

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_celery_beat",
    "django_celery_results",
]

LOCAL_APPS = [
    "apps.core",
    "apps.identity",
    "apps.permissions",
    "apps.audit",
    "apps.manufacturing",
    "apps.maintenance",
    "apps.analytics",
    "apps.integrations",
    "apps.warehouse",
    "apps.production",
    "apps.quality",
    "apps.notifications",
    "apps.tooling",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS 

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.audit.middleware.AuditMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_USER_MODEL = "identity.User"

LANGUAGE_CODE = "en-us"
USE_I18N = True
USE_TZ = True
TIME_ZONE = "America/Monterrey"

LANGUAGES = [
    ("en", "English"),
    ("es", "Español"),
]

STATIC_URL = "/static/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60
CELERY_RESULT_BACKEND = "django-db"
CELERY_CACHE_BACKEND = "django-cache"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "employee_id",
    "USER_ID_CLAIM": "employee_id",
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

PLEX_PROXY_URL    = env("PLEX_PROXY_URL", default="http://host.docker.internal:8001")
PLEX_PROXY_SECRET = require_env("PLEX_PROXY_SECRET")
PLEX_CACHE_TTL    = 300  # segundos — 5 minutos default
DEMAND_TEAMS_WEBHOOK_URL = env("DEMAND_TEAMS_WEBHOOK_URL", default="")
DEMAND_CHANGE_ALERTS_ENABLED = env.bool("DEMAND_CHANGE_ALERTS_ENABLED", default=False)
PACK_SHIP_TEAMS_ALERTS_ENABLED = env.bool("PACK_SHIP_TEAMS_ALERTS_ENABLED", default=False)
PACK_SHIP_TEAMS_WEBHOOK_URL = env("PACK_SHIP_TEAMS_WEBHOOK_URL", default="")

QWALL_PROXY_URL    = env("QWALL_PROXY_URL", default="http://host.docker.internal:8002")
ACTION_TRACKER_URL = env("ACTION_TRACKER_URL", default="")
ACTION_TRACKER_BOT_USER = env("ACTION_TRACKER_BOT_USER", default="")
ACTION_TRACKER_BOT_PASSWORD = env("ACTION_TRACKER_BOT_PASSWORD", default="")
QWALL_PROXY_TOKEN = require_env("QWALL_PROXY_TOKEN")


CELERY_BEAT_SCHEDULE = {
    "pack-ship-volvo-incident-monitor": {
        "task": "apps.production.tasks.monitor_pack_ship_incidents",
        "schedule": crontab(minute="*"),
    },
    "pack-ship-volvo-incident-teams": {
        "task": "apps.production.tasks.send_pack_ship_incident_alerts",
        # Fallback for failed immediate dispatch, retries, and old pending entries.
        "schedule": crontab(minute="*"),
    },

    "warehouse-demand-release-change-monitor": {
        "task": "apps.warehouse.release_change_tasks.monitor_demand_release_changes",
        "schedule": crontab(minute="*/15"),
    },
    "warehouse-demand-release-change-teams": {
        "task": "apps.warehouse.release_change_tasks.send_demand_release_change_alerts",
        "schedule": crontab(minute="*/5"),
    },
    "warehouse-demand-release-check": {
        "task": "apps.warehouse.tasks.check_monthly_demand_releases",
        "schedule": crontab(minute="*/15"),
    },
    "warehouse-demand-teams-delivery": {
        "task": "apps.warehouse.tasks.send_pending_demand_teams_alerts",
        "schedule": crontab(minute="*/5"),
    },
    "cogp-weekly-offenders-saturday": {
        "task": "apps.quality.cogp.tasks.stage_weekly_cogp_offenders",
        "schedule": crontab(minute=0, hour=7, day_of_week="saturday"),
    },
    "maintenance-weekly-offenders-saturday": {
        "task": "apps.maintenance.tasks.stage_weekly_maintenance_offenders_task",
        "schedule": crontab(minute=15, hour=7, day_of_week="saturday"),
    },
}
