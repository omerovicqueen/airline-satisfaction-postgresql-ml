import os
import json
import joblib
import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, render_template
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint

from db.db_config import get_connection

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "best_model.joblib")
METADATA_PATH = os.path.join(BASE_DIR, "models", "model_metadata.json")

app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

# Swagger UI yapılandırması (/apidocs adresinde açılır)
SWAGGER_URL = "/apidocs"
API_URL = "/static/swagger.json"
swaggerui_blueprint = get_swaggerui_blueprint(
    SWAGGER_URL,
    API_URL,
    config={"app_name": "Airline Passenger Satisfaction ML API"},
)
app.register_blueprint(swaggerui_blueprint, url_prefix=SWAGGER_URL)

# Doğrulama sabitleri (PostgreSQL CHECK kısıtları ile birebir uyumlu)
VALID_GENDERS = {"Male", "Female"}
VALID_CUSTOMER_TYPES = {"Loyal Customer", "disloyal Customer"}
VALID_TRAVEL_TYPES = {"Business travel", "Personal Travel"}
VALID_CLASSES = {"Business", "Eco", "Eco Plus"}

RATING_FIELDS = [
    "inflight_wifi_service",
    "departure_arrival_time_convenient",
    "ease_of_online_booking",
    "gate_location",
    "food_and_drink",
    "online_boarding",
    "seat_comfort",
    "inflight_entertainment",
    "onboard_service",
    "leg_room_service",
    "baggage_handling",
    "checkin_service",
    "inflight_service",
    "cleanliness",
]

ALL_FEATURES = [
    "gender",
    "customer_type",
    "type_of_travel",
    "travel_class",
    "age",
    "flight_distance",
    *RATING_FIELDS,
    "departure_delay_minutes",
    "arrival_delay_minutes",
]

# Eğitilmiş ML Pipeline'ını belleğe yükle
ml_model = None
model_metadata = {}


def load_ml_artifacts():
    """Diskteki eğitilmiş modeli ve metadata JSON dosyasını belleğe alır."""
    global ml_model, model_metadata
    if os.path.exists(MODEL_PATH):
        ml_model = joblib.load(MODEL_PATH)
        print(f"[OK] ML modeli belleğe yüklendi: {MODEL_PATH}")
    else:
        print(f"[UYARI] Model dosyası bulunamadı: {MODEL_PATH}. Önce train_model.py çalıştırın.")

    if os.path.exists(METADATA_PATH):
        with open(METADATA_PATH, "r", encoding="utf-8") as f:
            model_metadata = json.load(f)


load_ml_artifacts()


def validate_predict_payload(data):
    """POST /api/predict için gelen JSON gövdesini doğrular ve temizler."""
    if not isinstance(data, dict):
        return None, "Geçerli bir JSON nesnesi gönderilmelidir."

    required_fields = [f for f in ALL_FEATURES if f != "arrival_delay_minutes"]
    missing = [f for f in required_fields if f not in data or data[f] is None]
    if missing:
        return None, f"Eksik zorunlu alanlar: {', '.join(missing)}"

    cleaned = {}

    if data["gender"] not in VALID_GENDERS:
        return None, f"gender şu değerlerden biri olmalı: {sorted(VALID_GENDERS)}"
    cleaned["gender"] = data["gender"]

    if data["customer_type"] not in VALID_CUSTOMER_TYPES:
        return None, f"customer_type şu değerlerden biri olmalı: {sorted(VALID_CUSTOMER_TYPES)}"
    cleaned["customer_type"] = data["customer_type"]

    if data["type_of_travel"] not in VALID_TRAVEL_TYPES:
        return None, f"type_of_travel şu değerlerden biri olmalı: {sorted(VALID_TRAVEL_TYPES)}"
    cleaned["type_of_travel"] = data["type_of_travel"]

    if data["travel_class"] not in VALID_CLASSES:
        return None, f"travel_class şu değerlerden biri olmalı: {sorted(VALID_CLASSES)}"
    cleaned["travel_class"] = data["travel_class"]

    try:
        age = int(data["age"])
        if not (0 <= age <= 120):
            return None, "age 0 ile 120 arasında olmalıdır."
        cleaned["age"] = age

        flight_distance = int(data["flight_distance"])
        if flight_distance < 0:
            return None, "flight_distance negatif olamaz."
        cleaned["flight_distance"] = flight_distance

        departure_delay = int(data["departure_delay_minutes"])
        if departure_delay < 0:
            return None, "departure_delay_minutes negatif olamaz."
        cleaned["departure_delay_minutes"] = departure_delay

        raw_arrival = data.get("arrival_delay_minutes")
        if raw_arrival is None or raw_arrival == "":
            cleaned["arrival_delay_minutes"] = None
        else:
            arrival_delay = float(raw_arrival)
            if arrival_delay < 0:
                return None, "arrival_delay_minutes negatif olamaz."
            cleaned["arrival_delay_minutes"] = arrival_delay

        for field in RATING_FIELDS:
            val = int(data[field])
            if not (0 <= val <= 5):
                return None, f"{field} 0 ile 5 arasında tam sayı olmalıdır."
            cleaned[field] = val

    except (ValueError, TypeError):
        return None, "Sayısal alanlara geçerli sayılar girilmelidir."

    return cleaned, None


@app.route("/")
def home():
    """Frontend HTML dosyası hazırsa onu sunar, değilse API bilgi JSON'ı döner."""
    index_path = os.path.join(app.template_folder, "index.html")
    if os.path.exists(index_path):
        return render_template("index.html")
    return jsonify(
        {
            "status": "running",
            "message": "Airline Passenger Satisfaction ML API aktif!",
            "swagger_ui": "/apidocs",
            "endpoints": [
                "GET /api/health",
                "POST /api/predict",
                "GET /api/predictions",
                "DELETE /api/predictions/<id>",
                "GET /api/models",
                "GET /api/stats",
            ],
        }
    )


@app.route("/api/health", methods=["GET"])
def health_check():
    """Sistem, PostgreSQL ve ML model sağlık durumunu döndürür."""
    db_ok = False
    flight_count = 0
    error_msg = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM flights;")
        flight_count = cur.fetchone()[0]
        cur.close()
        conn.close()
        db_ok = True
    except Exception as e:
        error_msg = str(e)

    status_code = 200 if (db_ok and ml_model is not None) else 503
    return (
        jsonify(
            {
                "status": "healthy" if status_code == 200 else "degraded",
                "database_connected": db_ok,
                "total_flights_in_db": flight_count,
                "model_loaded": ml_model is not None,
                "active_model": model_metadata.get("model_name"),
                "error": error_msg,
            }
        ),
        status_code,
    )


@app.route("/api/predict", methods=["POST"])
def predict():
    """Yeni yolcu için ML tahmini yapar ve tüm veriyi + sonucu PostgreSQL'e kaydeder."""
    if ml_model is None:
        return jsonify({"error": "ML modeli yüklü değil. Önce scripts/train_model.py çalıştırın."}), 503

    payload = request.get_json(silent=True)
    cleaned, err = validate_predict_payload(payload)
    if err:
        return jsonify({"error": err}), 400

    # ML modeli için tek satırlık DataFrame hazırla (None -> np.nan dönüşümü ile)
    model_row = dict(cleaned)
    if model_row["arrival_delay_minutes"] is None:
        model_row["arrival_delay_minutes"] = np.nan

    input_df = pd.DataFrame([model_row], columns=ALL_FEATURES)
    pred_class = int(ml_model.predict(input_df)[0])
    probas = ml_model.predict_proba(input_df)[0]

    predicted_label = "satisfied" if pred_class == 1 else "neutral or dissatisfied"
    satisfied_prob = float(probas[1])
    confidence_score = float(np.max(probas))

    # Veritabanına atomik (tek transaction) kayıt: passengers -> flights -> service_ratings -> predictions
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT run_id, model_name FROM model_runs WHERE is_active = TRUE ORDER BY run_id DESC LIMIT 1;"
        )
        active_run = cur.fetchone()
        if not active_run:
            return jsonify({"error": "Veritabanında aktif model kaydı (model_runs) bulunamadı."}), 500
        run_id, active_model_name = active_run

        cur.execute(
            """
            INSERT INTO passengers (gender, customer_type, age)
            VALUES (%s, %s, %s)
            RETURNING passenger_id;
            """,
            (cleaned["gender"], cleaned["customer_type"], cleaned["age"]),
        )
        passenger_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO flights (
                passenger_id, type_of_travel, travel_class, flight_distance,
                departure_delay_minutes, arrival_delay_minutes, satisfaction, dataset_split
            )
            VALUES (%s, %s, %s, %s, %s, %s, NULL, 'live')
            RETURNING flight_id;
            """,
            (
                passenger_id,
                cleaned["type_of_travel"],
                cleaned["travel_class"],
                cleaned["flight_distance"],
                cleaned["departure_delay_minutes"],
                cleaned["arrival_delay_minutes"],
            ),
        )
        flight_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO service_ratings (
                flight_id, inflight_wifi_service, departure_arrival_time_convenient,
                ease_of_online_booking, gate_location, food_and_drink, online_boarding,
                seat_comfort, inflight_entertainment, onboard_service, leg_room_service,
                baggage_handling, checkin_service, inflight_service, cleanliness
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """,
            (flight_id, *[cleaned[f] for f in RATING_FIELDS]),
        )

        cur.execute(
            """
            INSERT INTO predictions (
                flight_id, run_id, predicted_satisfaction, confidence_score, prediction_source
            )
            VALUES (%s, %s, %s, %s, 'api_live')
            RETURNING prediction_id, predicted_at;
            """,
            (flight_id, run_id, predicted_label, confidence_score),
        )
        prediction_id, predicted_at = cur.fetchone()
        conn.commit()

        return (
            jsonify(
                {
                    "prediction_id": prediction_id,
                    "passenger_id": passenger_id,
                    "flight_id": flight_id,
                    "run_id": run_id,
                    "model_name": active_model_name,
                    "predicted_satisfaction": predicted_label,
                    "confidence_score": round(confidence_score, 4),
                    "satisfied_probability": round(satisfied_prob, 4),
                    "predicted_at": predicted_at.isoformat(),
                    "saved_to_db": True,
                }
            ),
            201,
        )
    except Exception as e:
        conn.rollback()
        return jsonify({"error": f"Veritabanı kayıt hatası: {str(e)}"}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/api/predictions", methods=["GET"])
def get_predictions():
    """PostgreSQL'deki tahmin kayıtlarını (api_live, batch_test veya all) listeler."""
    source = request.args.get("source", "api_live")
    if source not in {"api_live", "batch_test", "all"}:
        return jsonify({"error": "source parametresi 'api_live', 'batch_test' veya 'all' olmalıdır."}), 400

    try:
        limit = int(request.args.get("limit", 20))
        limit = max(1, min(limit, 100))
    except ValueError:
        return jsonify({"error": "limit geçerli bir tam sayı olmalıdır."}), 400

    conn = get_connection()
    cur = conn.cursor()
    try:
        where_clause = "" if source == "all" else "WHERE pr.prediction_source = %s"
        params = [limit] if source == "all" else [source, limit]

        query = f"""
            SELECT
                pr.prediction_id,
                pr.flight_id,
                p.passenger_id,
                p.gender,
                p.customer_type,
                p.age,
                f.type_of_travel,
                f.travel_class,
                f.flight_distance,
                f.departure_delay_minutes,
                f.satisfaction AS actual_satisfaction,
                pr.predicted_satisfaction,
                pr.confidence_score,
                pr.prediction_source,
                mr.model_name,
                pr.predicted_at
            FROM predictions pr
            INNER JOIN flights f ON pr.flight_id = f.flight_id
            INNER JOIN passengers p ON f.passenger_id = p.passenger_id
            INNER JOIN model_runs mr ON pr.run_id = mr.run_id
            {where_clause}
            ORDER BY pr.predicted_at DESC, pr.prediction_id DESC
            LIMIT %s;
        """
        cur.execute(query, params)
        rows = cur.fetchall()
        items = [
            {
                "prediction_id": r[0],
                "flight_id": r[1],
                "passenger_id": r[2],
                "gender": r[3],
                "customer_type": r[4],
                "age": r[5],
                "type_of_travel": r[6],
                "travel_class": r[7],
                "flight_distance": r[8],
                "departure_delay_minutes": r[9],
                "actual_satisfaction": r[10],
                "predicted_satisfaction": r[11],
                "confidence_score": round(float(r[12]), 4),
                "prediction_source": r[13],
                "model_name": r[14],
                "predicted_at": r[15].isoformat() if r[15] else None,
            }
            for r in rows
        ]
        return jsonify({"count": len(items), "source": source, "predictions": items}), 200
    finally:
        cur.close()
        conn.close()


@app.route("/api/predictions/<int:prediction_id>", methods=["DELETE"])
def delete_prediction(prediction_id):
    """Belirli bir tahmini (canlı kayıtsa bağlı uçuş ve yolcusuyla birlikte) siler."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT pr.prediction_source, f.passenger_id
            FROM predictions pr
            INNER JOIN flights f ON pr.flight_id = f.flight_id
            WHERE pr.prediction_id = %s;
            """,
            (prediction_id,),
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"error": f"prediction_id={prediction_id} bulunamadı."}), 404

        pred_source, passenger_id = row
        if pred_source == "api_live":
            # ON DELETE CASCADE sayesinde flights, service_ratings ve predictions da temizlenir
            cur.execute("DELETE FROM passengers WHERE passenger_id = %s;", (passenger_id,))
        else:
            cur.execute("DELETE FROM predictions WHERE prediction_id = %s;", (prediction_id,))

        conn.commit()
        return jsonify({"deleted": True, "prediction_id": prediction_id, "source": pred_source}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/api/models", methods=["GET"])
def get_models():
    """model_runs tablosundaki tüm model performans metriklerini döndürür."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT
                run_id, model_name, train_row_count, test_row_count,
                accuracy, precision_score, recall_score, f1_score, roc_auc,
                db_fetch_time_ms, train_time_sec, is_active, trained_at
            FROM model_runs
            ORDER BY run_id DESC;
            """
        )
        rows = cur.fetchall()
        runs = [
            {
                "run_id": r[0],
                "model_name": r[1],
                "train_row_count": r[2],
                "test_row_count": r[3],
                "accuracy": round(float(r[4]), 4),
                "precision": round(float(r[5]), 4),
                "recall": round(float(r[6]), 4),
                "f1_score": round(float(r[7]), 4),
                "roc_auc": round(float(r[8]), 4),
                "db_fetch_time_ms": round(float(r[9]), 2),
                "train_time_sec": round(float(r[10]), 2),
                "is_active": bool(r[11]),
                "trained_at": r[12].isoformat() if r[12] else None,
            }
            for r in rows
        ]
        return (
            jsonify(
                {
                    "models": runs,
                    "top_features": model_metadata.get("top_features", []),
                    "confusion_matrix": model_metadata.get("confusion_matrix", []),
                }
            ),
            200,
        )
    finally:
        cur.close()
        conn.close()


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """PostgreSQL'den genel veri seti ve canlı tahmin istatistiklerini döndürür."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT dataset_split, COUNT(*) FROM flights GROUP BY dataset_split;")
        splits = {row[0]: int(row[1]) for row in cur.fetchall()}

        cur.execute(
            """
            SELECT travel_class,
                   COUNT(*) AS total,
                   SUM(CASE WHEN satisfaction = 'satisfied' THEN 1 ELSE 0 END) AS satisfied_cnt
            FROM flights
            WHERE satisfaction IS NOT NULL
            GROUP BY travel_class
            ORDER BY travel_class;
            """
        )
        by_class = [
            {
                "travel_class": r[0],
                "total": int(r[1]),
                "satisfied": int(r[2]),
                "satisfaction_rate": round((int(r[2]) / int(r[1])) * 100, 2) if r[1] else 0,
            }
            for r in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT predicted_satisfaction, COUNT(*)
            FROM predictions
            WHERE prediction_source = 'api_live'
            GROUP BY predicted_satisfaction;
            """
        )
        live_breakdown = {row[0]: int(row[1]) for row in cur.fetchall()}

        return (
            jsonify(
                {
                    "dataset_splits": splits,
                    "total_records": sum(splits.values()),
                    "satisfaction_by_class": by_class,
                    "live_predictions": {
                        "total": sum(live_breakdown.values()),
                        "satisfied": live_breakdown.get("satisfied", 0),
                        "neutral_or_dissatisfied": live_breakdown.get("neutral or dissatisfied", 0),
                    },
                }
            ),
            200,
        )
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    print(f"Sunucu başlatılıyor -> http://127.0.0.1:{port} | Swagger: http://127.0.0.1:{port}/apidocs")
    app.run(host="0.0.0.0", port=port, debug=debug_mode)