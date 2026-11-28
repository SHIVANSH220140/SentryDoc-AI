FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -r app && mkdir -p /srv/data && chown app /srv/data
USER app
ENV APP_ENV=production DATA_DIR=/srv/data
EXPOSE 8000
# One worker: rate limits and document sessions are in-process memory (see ARCHITECTURE.md).
CMD ["uvicorn", "app.main:get_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
