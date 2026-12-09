# Read-only CommerceIQ dashboard (demo backend). Build: docker build -t commerceiq-dashboard .
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 COMMERCEIQ_DATA_BACKEND=demo LOG_FORMAT=json
WORKDIR /app
COPY dashboard/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --create-home appuser
COPY commerceiq/ commerceiq/
COPY dashboard/ dashboard/
COPY analytics/__init__.py analytics/power.py analytics/
COPY .streamlit/ .streamlit/
COPY data/demo/ data/demo/
USER appuser
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "dashboard/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
