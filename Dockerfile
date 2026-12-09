# Runs the API in Linux instead of directly on the computer. Used by the
# optional "api" service in docker-compose.yml, for when Python packages
# won't load on the host (for example, Smart App Control on Windows).
FROM python:3.14-slim

WORKDIR /src

COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt

COPY app app
COPY scripts scripts
COPY data data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
