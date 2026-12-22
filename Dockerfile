FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config ./config
COPY sql ./sql
COPY src ./src
COPY tests ./tests
COPY pyproject.toml ./
RUN pip install --no-cache-dir --no-deps -e .
ENV PYTHONUNBUFFERED=1 PYTHONWARNINGS=ignore RATECARD_HOME=/app RATECARD_LOCAL_DB=/data/warehouse
