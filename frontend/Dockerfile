FROM python:3.12-slim
WORKDIR /app
COPY frontend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --create-home appuser
COPY frontend /app/frontend
USER appuser
ENV PORT=8080 PYTHONUNBUFFERED=1 HOME=/home/appuser
CMD ["sh", "-c", "streamlit run frontend/app.py --server.address=0.0.0.0 --server.port=${PORT} --server.headless=true"]