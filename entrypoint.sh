#!/bin/sh
set -e

echo "Esperando a la base de datos..."
python - <<'EOF'
import os, time, psycopg
for i in range(60):
    try:
        psycopg.connect(
            dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"], host=os.environ.get("POSTGRES_HOST", "db"),
            port=os.environ.get("POSTGRES_PORT", "5432"), connect_timeout=3,
        ).close()
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("No se pudo conectar a la base de datos")
EOF

python manage.py migrate --noinput
python manage.py collectstatic --noinput >/dev/null

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput 2>/dev/null && echo "Superusuario creado: $DJANGO_SUPERUSER_USERNAME" || true
fi

exec "$@"
