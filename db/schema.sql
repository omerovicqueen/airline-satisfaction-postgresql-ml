-- ============================================================
-- Airline Passenger Satisfaction - PostgreSQL 3NF Şeması
-- ============================================================

-- 1. Yolcular Tablosu (Demografik Bilgiler)
CREATE TABLE IF NOT EXISTS passengers (
    passenger_id SERIAL PRIMARY KEY,
    gender VARCHAR(10) NOT NULL CHECK (gender IN ('Male', 'Female')),
    customer_type VARCHAR(25) NOT NULL CHECK (customer_type IN ('Loyal Customer', 'disloyal Customer')),
    age SMALLINT NOT NULL CHECK (age >= 0 AND age <= 120),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Uçuşlar Tablosu (Uçuş Detayları, Gecikmeler ve Gerçek Etiket)
CREATE TABLE IF NOT EXISTS flights (
    flight_id SERIAL PRIMARY KEY,
    passenger_id INTEGER NOT NULL REFERENCES passengers(passenger_id) ON DELETE CASCADE,
    type_of_travel VARCHAR(20) NOT NULL CHECK (type_of_travel IN ('Business travel', 'Personal Travel')),
    travel_class VARCHAR(15) NOT NULL CHECK (travel_class IN ('Business', 'Eco', 'Eco Plus')),
    flight_distance INTEGER NOT NULL CHECK (flight_distance >= 0),
    departure_delay_minutes INTEGER NOT NULL DEFAULT 0 CHECK (departure_delay_minutes >= 0),
    arrival_delay_minutes DOUBLE PRECISION CHECK (arrival_delay_minutes IS NULL OR arrival_delay_minutes >= 0),
    satisfaction VARCHAR(30) CHECK (satisfaction IS NULL OR satisfaction IN ('satisfied', 'neutral or dissatisfied')),
    dataset_split VARCHAR(10) NOT NULL DEFAULT 'live' CHECK (dataset_split IN ('train', 'test', 'live')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Hizmet Değerlendirme Puanları Tablosu (1-to-1 Uçuş İlişkisi)
CREATE TABLE IF NOT EXISTS service_ratings (
    rating_id SERIAL PRIMARY KEY,
    flight_id INTEGER NOT NULL UNIQUE REFERENCES flights(flight_id) ON DELETE CASCADE,
    inflight_wifi_service SMALLINT NOT NULL CHECK (inflight_wifi_service BETWEEN 0 AND 5),
    departure_arrival_time_convenient SMALLINT NOT NULL CHECK (departure_arrival_time_convenient BETWEEN 0 AND 5),
    ease_of_online_booking SMALLINT NOT NULL CHECK (ease_of_online_booking BETWEEN 0 AND 5),
    gate_location SMALLINT NOT NULL CHECK (gate_location BETWEEN 0 AND 5),
    food_and_drink SMALLINT NOT NULL CHECK (food_and_drink BETWEEN 0 AND 5),
    online_boarding SMALLINT NOT NULL CHECK (online_boarding BETWEEN 0 AND 5),
    seat_comfort SMALLINT NOT NULL CHECK (seat_comfort BETWEEN 0 AND 5),
    inflight_entertainment SMALLINT NOT NULL CHECK (inflight_entertainment BETWEEN 0 AND 5),
    onboard_service SMALLINT NOT NULL CHECK (onboard_service BETWEEN 0 AND 5),
    leg_room_service SMALLINT NOT NULL CHECK (leg_room_service BETWEEN 0 AND 5),
    baggage_handling SMALLINT NOT NULL CHECK (baggage_handling BETWEEN 0 AND 5),
    checkin_service SMALLINT NOT NULL CHECK (checkin_service BETWEEN 0 AND 5),
    inflight_service SMALLINT NOT NULL CHECK (inflight_service BETWEEN 0 AND 5),
    cleanliness SMALLINT NOT NULL CHECK (cleanliness BETWEEN 0 AND 5)
);

-- 4. ML Model Eğitim Geçmişi ve Metrikleri Tablosu
CREATE TABLE IF NOT EXISTS model_runs (
    run_id SERIAL PRIMARY KEY,
    model_name VARCHAR(50) NOT NULL,
    train_row_count INTEGER NOT NULL,
    test_row_count INTEGER NOT NULL,
    accuracy DOUBLE PRECISION NOT NULL,
    precision_score DOUBLE PRECISION NOT NULL,
    recall_score DOUBLE PRECISION NOT NULL,
    f1_score DOUBLE PRECISION NOT NULL,
    roc_auc DOUBLE PRECISION NOT NULL,
    db_fetch_time_ms DOUBLE PRECISION NOT NULL,
    train_time_sec DOUBLE PRECISION NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. ML Tahmin Sonuçları Tablosu (İki Yönlü Veri Akışı)
CREATE TABLE IF NOT EXISTS predictions (
    prediction_id SERIAL PRIMARY KEY,
    flight_id INTEGER NOT NULL REFERENCES flights(flight_id) ON DELETE CASCADE,
    run_id INTEGER NOT NULL REFERENCES model_runs(run_id) ON DELETE CASCADE,
    predicted_satisfaction VARCHAR(30) NOT NULL CHECK (predicted_satisfaction IN ('satisfied', 'neutral or dissatisfied')),
    confidence_score DOUBLE PRECISION NOT NULL CHECK (confidence_score >= 0 AND confidence_score <= 1),
    prediction_source VARCHAR(20) NOT NULL DEFAULT 'batch_test' CHECK (prediction_source IN ('batch_test', 'api_live')),
    predicted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- PERFORMANS İNDEKSLERİ (B-Tree)
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_flights_passenger_id ON flights(passenger_id);
CREATE INDEX IF NOT EXISTS idx_flights_dataset_split ON flights(dataset_split);
CREATE INDEX IF NOT EXISTS idx_flights_class_satisfaction ON flights(travel_class, satisfaction);
CREATE INDEX IF NOT EXISTS idx_predictions_flight_id ON predictions(flight_id);
CREATE INDEX IF NOT EXISTS idx_predictions_run_id ON predictions(run_id);
CREATE INDEX IF NOT EXISTS idx_predictions_source_time ON predictions(prediction_source, predicted_at DESC);

-- ============================================================
-- ANALİTİK / ML GÖRÜNÜMÜ (VIEW)
-- 3 normalize tabloyu ML eğitimi için tek sorguda birleştirir
-- ============================================================
CREATE OR REPLACE VIEW v_ml_dataset AS
SELECT
    f.flight_id,
    p.passenger_id,
    p.gender,
    p.customer_type,
    p.age,
    f.type_of_travel,
    f.travel_class,
    f.flight_distance,
    sr.inflight_wifi_service,
    sr.departure_arrival_time_convenient,
    sr.ease_of_online_booking,
    sr.gate_location,
    sr.food_and_drink,
    sr.online_boarding,
    sr.seat_comfort,
    sr.inflight_entertainment,
    sr.onboard_service,
    sr.leg_room_service,
    sr.baggage_handling,
    sr.checkin_service,
    sr.inflight_service,
    sr.cleanliness,
    f.departure_delay_minutes,
    f.arrival_delay_minutes,
    f.satisfaction,
    f.dataset_split
FROM flights f
INNER JOIN passengers p ON f.passenger_id = p.passenger_id
INNER JOIN service_ratings sr ON f.flight_id = sr.flight_id;