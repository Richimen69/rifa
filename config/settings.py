import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, "1" if default else "0").strip().lower() in ("1", "true", "si", "sí", "yes")


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "solo-para-desarrollo-cambiar")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rifa",
]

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

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "postgres"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "db"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    # Solo para pruebas rápidas sin Docker. SQLite NO bloquea filas:
    # para la rifa real usa Postgres (docker compose).
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/admin/login/"

if env_bool("DJANGO_HTTPS", False):
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---- Configuración de la rifa ----
RIFA = {
    "EMPRESA": os.environ.get("RIFA_EMPRESA", "Toyota"),
    "TITULO": os.environ.get("RIFA_TITULO", "Rifa navideña 2026"),
    # Si es true, además del NSS se pide el número de empleado.
    "REQUIERE_NUM_EMPLEADO": env_bool("RIFA_REQUIERE_NUM_EMPLEADO", False),
    # Fechas ISO en hora local, p. ej. 2026-12-18T09:00. Vacío = sin límite.
    "INICIO": os.environ.get("RIFA_INICIO", ""),
    "FIN": os.environ.get("RIFA_FIN", ""),
    "PREFIJO_FOLIO": os.environ.get("RIFA_PREFIJO_FOLIO", "T26"),
    "TEXTO_ENTREGA": os.environ.get("RIFA_TEXTO_ENTREGA", "Recoge tu regalo en Recursos Humanos con este comprobante."),
    "TEXTO_BOLETO": os.environ.get(
        "RIFA_TEXTO_BOLETO",
        "Participas automáticamente en el sorteo final. Te avisaremos si resultas ganador.",
    ),
    # Límite de intentos fallidos por IP (evita que alguien pruebe NSS al azar).
    "MAX_INTENTOS_FALLIDOS": int(os.environ.get("RIFA_MAX_INTENTOS_FALLIDOS", "8")),
    "VENTANA_MINUTOS": int(os.environ.get("RIFA_VENTANA_MINUTOS", "15")),
    # Ponlo en true solo si la app está detrás de un proxy (nginx, Caddy) que fija X-Forwarded-For.
    "CONFIAR_X_FORWARDED_FOR": env_bool("RIFA_CONFIAR_X_FORWARDED_FOR", False),
}
