import os
from pathlib import Path

# --- Sanitize CLOUDINARY_URL Environment Variable ---
raw_c_url = os.environ.get("CLOUDINARY_URL", "")
if raw_c_url:
    clean_c = raw_c_url.strip().strip("\"' ")
    if "cloudinary://" in clean_c:
        clean_c = "cloudinary://" + clean_c.split("cloudinary://", 1)[1].strip("\"' ")
    if clean_c.startswith("cloudinary://"):
        os.environ["CLOUDINARY_URL"] = clean_c
    else:
        # Invalid scheme: remove from os.environ to prevent fatal startup crash in cloudinary package
        os.environ.pop("CLOUDINARY_URL", None)
else:
    c_name = os.environ.get("CLOUDINARY_CLOUD_NAME")
    c_key = os.environ.get("CLOUDINARY_API_KEY")
    c_secret = os.environ.get("CLOUDINARY_API_SECRET")
    if c_name and c_key and c_secret:
        os.environ["CLOUDINARY_URL"] = f"cloudinary://{c_key}:{c_secret}@{c_name}"

# 1. Base Directory Location
# This calculates the absolute path to your root folder dynamically
BASE_DIR = Path(__file__).resolve().parent.parent

# 2. Security Configurations
SECRET_KEY = "django-insecure-scratch-development-key-rules"
DEBUG = True
ALLOWED_HOSTS = ['*']

CSRF_TRUSTED_ORIGINS = [
    'https://*.vercel.app',
    'https://*.netlify.app',
    'https://*.ngrok-free.dev',
    'https://*.ngrok.io',
    'https://*.render.com',
    'https://*.onrender.com',
]

# 3. Installed Apps Registry
# This tells Django to activate its internal modules AND our custom code app
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "cloudinary_storage",
    "cloudinary",
    "questions",  # This links our custom workspace folder!
    "eptb"
]

# 4. Middleware Security & Sessions Layer
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# 5. Routing Entry Point
ROOT_URLCONF = "config.urls"

# 6. HTML Template Configurations
# This tells Django to look inside our templates folder to find the visual components
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "questions" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "questions.context_processors.navbar_choices",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# 7. Database Configuration
# Supports DATABASE_URL (e.g. Neon, Supabase PostgreSQL), Vercel /tmp writable fallback, and local SQLite
database_connection_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
if database_connection_url:
    import dj_database_url
    db_cfg = dj_database_url.config(
        default=database_connection_url,
        conn_max_age=600,
        conn_health_checks=True,
    )
    # Neon PgBouncer transaction pooler does not support server-side named cursors
    db_cfg["DISABLE_SERVER_SIDE_CURSORS"] = True
    DATABASES = {
        "default": db_cfg
    }
elif os.environ.get("VERCEL"):
    import shutil
    tmp_db = Path("/tmp/db.sqlite3")
    bundled_db = BASE_DIR / "db.sqlite3"
    if not tmp_db.exists() and bundled_db.exists():
        try:
            shutil.copy2(bundled_db, tmp_db)
        except Exception:
            pass
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(tmp_db) if tmp_db.exists() else bundled_db,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# External TB-WIN / CockroachDB Reference Registry (Read-only lookup for Step 8)
# Uses direct psycopg2 connection in TbWinPostgresProvider so Django's PostgreSQL >=14
# check does not reject CockroachDB's PostgreSQL 13 wire banner.
TBWIN_DATABASE_URL = (
    os.environ.get("TBWIN_DATABASE_URL")
    or os.environ.get("COCKROACH_DATABASE_URL")
    or ""
).strip()
VACCINE_REGISTRY_BACKEND = os.environ.get(
    "VACCINE_REGISTRY_BACKEND",
    "tbwin" if TBWIN_DATABASE_URL else "local",
).strip().lower()

# 8. Localization Setup
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# 9. Static & Media Assets Routing
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

cloudinary_url = os.environ.get("CLOUDINARY_URL")
if cloudinary_url:
    CLOUDINARY_STORAGE = {
        "CLOUDINARY_URL": cloudinary_url,
    }
    DEFAULT_FILE_STORAGE = "cloudinary_storage.storage.MediaCloudinaryStorage"
    STORAGES = {
        "default": {
            "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }
else:
    STATICFILES_STORAGE = "whitenoise.storage.CompressedStaticFilesStorage"
    MEDIA_URL = "/media/"
    if os.environ.get("VERCEL"):
        import shutil
        MEDIA_ROOT = Path("/tmp/media")
        try:
            MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
            bundled_media = BASE_DIR / "media"
            if bundled_media.exists():
                for item in bundled_media.iterdir():
                    dest = MEDIA_ROOT / item.name
                    if not dest.exists():
                        if item.is_dir():
                            shutil.copytree(item, dest)
                        else:
                            shutil.copy2(item, dest)
        except Exception:
            pass
        FILE_UPLOAD_TEMP_DIR = "/tmp"
    else:
        MEDIA_ROOT = BASE_DIR / "media"


FILE_UPLOAD_MAX_MEMORY_SIZE = 10485760  # 10 MB limit per photo
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 10. Central Sync Backend & Nikshay Bridge Integration
CENTRAL_BACKEND_URL = "http://127.0.0.1:8001"  # Default on-premise backend URL
CENTRAL_BACKEND_USER = "admin"
CENTRAL_BACKEND_PASSWORD = "adminpassword"

NIKSHAY_SYNC_TOKEN = os.environ.get("NIKSHAY_SYNC_TOKEN", "").strip()

LOGIN_URL = "/"
