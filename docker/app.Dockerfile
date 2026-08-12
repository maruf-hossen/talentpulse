FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

WORKDIR /app
COPY control_plane/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY tpcore      /app/tpcore
COPY control_plane /app/control_plane
COPY sql           /app/sql
COPY scripts       /app/scripts

ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "control_plane.backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "/app"]
