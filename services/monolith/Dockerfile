# Build from the repository root (M2.2): docker build -f services/monolith/Dockerfile .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY services/monolith/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The shared library (section 7 step 3). Installed in editable mode, so that in development
# the compose file can mount libs/sanaa_common over it and a change is seen at once.
COPY libs/sanaa_common /tmp/sanaa_common
RUN pip install --no-cache-dir -e /tmp/sanaa_common
COPY services/monolith/ .
