# The auth service (M3.1). Build from the repository root:
#   docker build -f services/auth/Dockerfile .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY services/auth/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The shared library (section 7 step 3), editable so the compose file can mount it in dev.
COPY libs/sanaa_common /tmp/sanaa_common
RUN pip install --no-cache-dir -e /tmp/sanaa_common
COPY services/auth/ .
EXPOSE 8001
# Production settings (DEBUG off, real keys required). The GP dev.py forces DEBUG=True.
ENV DJANGO_SETTINGS_MODULE=config.settings.prod
# Registers the HTTP service in Consul, then runs the command (M5.1); see docker/entrypoint.sh.
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8001", "--workers", "3"]
