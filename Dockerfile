FROM python:3.11-slim
WORKDIR /app
COPY client.py server.py ./
CMD ["python", "client.py", "--host", "server", "--port", "5005", "--log", "/app/telemetry_log.csv"]
