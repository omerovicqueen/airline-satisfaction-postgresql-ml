# ✈️ Airline Passenger Satisfaction — PostgreSQL & ML Entegrasyonu

PostgreSQL (3NF ilişkisel veritabanı) ile `scikit-learn` makine öğrenmesi sınıflandırma modeli arasında **iki yönlü veri akışı** kuran uçtan uca karar destek sistemi.

## 🚀 Öne Çıkan Özellikler
- **İlişkisel 3NF Veritabanı (PostgreSQL 16):** 5 normalize tablo (`passengers`, `flights`, `service_ratings`, `model_runs`, `predictions`), 6 B-Tree indeksi ve `v_ml_dataset` görünümü (`VIEW`).
- **Sıfır CSV Bağımlı ML Hattı:** Model eğitim/test verisini doğrudan PostgreSQL'den SQL `JOIN` ile çeker; metrikleri ve `25.976` test tahminini tekrar veritabanına geri yazar.
- **Flask REST API + Swagger UI + Postman:** OpenAPI 3.0 (`/apidocs`) dokümantasyonu ve atomik ACID transaction kayıt yönetimi.
- **Etkileşimli Web Arayüzü:** Canlı yolcu memnuniyeti tahmini, model karşılaştırma tablosu, özellik önem grafiği ve veritabanı tahmin geçmişi.
- **Tek Komutla Docker Kurulumu:** `Dockerfile` ve `docker-compose.yml` ile otomatik şema kurulumu, veri yükleme, model eğitimi ve Gunicorn sunucusu.

---

## 📊 Deneysel Sonuçlar

### Makine Öğrenmesi (Random Forest — 25.976 Test Kaydı)
| Metrik | Değer |
| :--- | :---: |
| **Accuracy (Doğruluk)** | **%96,27** *(25.008 / 25.976)* |
| **Precision (Kesinlik)** | **%97,06** |
| **Recall (Duyarlılık)** | **%94,37** |
| **F1-Score (Seçim Kriteri)** | **%95,70** |
| **Hata Oranı** | **%3,73** |

### PostgreSQL İndeks Performans Testi (`EXPLAIN ANALYZE`)
| Sorgu Senaryosu | İndeksli | İndekssiz | Hızlanma |
| :--- | :---: | :---: | :---: |
| Tekil Yolcu + 3 Tablo `JOIN` | `1,202 ms` | `73,593 ms` | **61,23x** |
| Bileşik İndeksli Analitik Filtre | `2,006 ms` | `26,569 ms` | **13,24x** |
| Toplu ML Eğitim Verisi (`103.904` satır — %80) | `425,380 ms` | `278,492 ms` | **0,65x** *(Seq Scan avantajı)* |

---

## 🐳 Docker ile Tek Komutla Çalıştırma

```bash
git clone https://github.com/KULLANICI_ADIN/airline-satisfaction-postgresql-ml.git
cd airline-satisfaction-postgresql-ml
docker compose up --build
```

Sistem ayağa kalktığında:
- **Web Arayüzü (Frontend):** `http://localhost:5000`
- **Swagger UI (API Dokümantasyonu):** `http://localhost:5000/apidocs`
- **Sağlık Kontrolü:** `http://localhost:5000/api/health`
- **Docker PostgreSQL:** `127.0.0.1:5433` *(DB: `airline_db`, Kullanıcı: `postgres`)*

Durdurmak için: `docker compose down`

---

## 🔌 API Uç Noktaları

| Metot | Endpoint | Görev |
| :---: | :--- | :--- |
| `GET` | `/api/health` | API, PostgreSQL ve ML model sağlık durumu |
| `POST` | `/api/predict` | Canlı tahmin üretir ve tek transaction ile 4 tabloya kaydeder |
| `GET` | `/api/predictions` | Canlı (`api_live`) ve test (`batch_test`) tahmin geçmişi |
| `DELETE` | `/api/predictions/<id>` | Seçilen canlı tahmini ilişkili kayıtlarıyla siler |
| `GET` | `/api/models` | `model_runs` metrikleri ve en etkili özellikler |
| `GET` | `/api/stats` | Veritabanından canlı kayıt ve memnuniyet istatistikleri |

---

## 📁 Proje Yapısı

```text
├── data/            # train.csv (103.904) ve test.csv (25.976)
├── db/              # schema.sql (3NF + indeksler + VIEW) ve db_config.py
├── scripts/         # load_data.py, train_model.py, benchmark_db.py, docker_entrypoint.py
├── models/          # best_model.joblib (otomatik üretilir) ve model_metadata.json
├── static/          # swagger.json, style.css, app.js
├── templates/       # index.html
├── docs/            # Sistem mimarisi, iş akışı ve ER diyagramları
├── app.py           # Flask REST API
├── Dockerfile
└── docker-compose.yml
```

---

## 🔗 Proje Bağlantıları
- **Medium Makalesi:** `[https://medium.com/@azramrgl/postgresql-makine-%C3%B6%C4%9Frenmesi-ve-docker-ile-u%C3%A7tan-uca-yolcu-memnuniyeti-tahmin-sistemi-nas%C4%B1l-a499ae284d4e?postPublishedType=initial]