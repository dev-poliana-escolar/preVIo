FROM python:3.12-slim

# Logs 
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PREVIO_DADOS=/app/dados

WORKDIR /app

# instala dependências primeiro: o cache do Docker só refaz esta etapa se o requirements mudar
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5000

CMD ["python", "app.py"]