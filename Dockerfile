FROM docker.io/node:26.15.0-trixie-slim AS css
WORKDIR /app
COPY . .
RUN npm ci && npm run build:css

FROM docker.io/python:3.13-slim-trixie AS deps
COPY requirements.txt requirements-db.txt ./
RUN pip install --no-cache-dir --target /deps -r requirements-db.txt

FROM gcr.io/distroless/python3-debian13:nonroot
ENV PYTHONPATH=/deps PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=deps /deps /deps
COPY . .
COPY --from=css /app/static/css/output.css static/css/output.css

EXPOSE 8000
CMD ["-m", "gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "12", "--threads", "36"]