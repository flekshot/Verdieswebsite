FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir 'gunicorn>=23,<26'
COPY . /app/
EXPOSE 8080
CMD ["python", "/app/amvera_boot.py"]
