# Wersja serwerowa (wspólna baza dla zespołu): docker build -t tabele . && docker run -p 5050:5050 -v tabele_dane:/data tabele
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV TP_DATA_DIR=/data TP_HOST=0.0.0.0 TP_PORT=5050
EXPOSE 5050
CMD ["python", "app.py", "--no-browser"]
