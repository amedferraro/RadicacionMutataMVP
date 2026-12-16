#!/bin/sh
set -e

echo "==> Aplicando migraciones de base de datos..."
python manage.py migrate --noinput

echo "==> Cargando datos iniciales (idempotente)..."
python manage.py cargar_datos_iniciales

echo "==> Iniciando servidor de desarrollo Django..."
exec python manage.py runserver 0.0.0.0:8000
