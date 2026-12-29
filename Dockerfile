FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py search.py summarize.py index.py relay.py ./

# Group index lives on a volume so it survives restarts.
ENV INDEX_DB=/data/index.db
RUN mkdir -p /data && useradd --create-home bot && chown -R bot /data /app
USER bot
VOLUME ["/data"]

CMD ["python", "bot.py"]
