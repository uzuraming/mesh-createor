# Cloud Run 用。ffmpeg と日本語フォント（IPAゴシック）を入れる。
FROM python:3.13-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-ipafont-gothic \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY mmcloud ./mmcloud

ENV PYTHONUNBUFFERED=1 \
    MMCLOUD_FONT=/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf
RUN useradd --create-home app
USER app

# 書き出し（ffmpeg）は CPU を使うので、1インスタンスあたりの同時処理は少なめにする
CMD exec gunicorn --bind :$PORT --workers 1 --threads 4 --timeout 120 mmcloud.wsgi:app
