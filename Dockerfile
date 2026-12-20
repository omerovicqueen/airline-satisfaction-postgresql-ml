# Hafif ve güvenli resmi Python 3.11 imajı
FROM python:3.11-slim

# .pyc dosyalarını engelle ve logların anında görünmesini sağla
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Konteyner içi çalışma dizini
WORKDIR /app

# Docker katman önbelleği (layer cache) için önce sadece bağımlılıkları kopyala ve kur
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt gunicorn

# Proje dosyalarını konteynere kopyala
COPY . .

# Uygulama portunu belirt
EXPOSE 5000

# Konteyner başlarken DB bekleme, veri yükleme, ML eğitimi ve Gunicorn başlatma
CMD ["python", "scripts/docker_entrypoint.py"]