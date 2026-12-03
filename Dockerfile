FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY tools ./tools

RUN useradd --create-home --uid 1000 bot && mkdir -p /app/import && chown bot /app/import
USER bot

CMD ["python", "-m", "app.bot.main"]
