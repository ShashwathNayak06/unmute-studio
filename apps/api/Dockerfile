FROM python:3.14-slim
WORKDIR /srv/api
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg util-linux fonts-noto-core fontconfig \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--no-access-log"]
