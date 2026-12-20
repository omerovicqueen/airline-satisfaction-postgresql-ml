import os
import sys
import json
import time
import joblib
import numpy as np
import pandas as pd
from psycopg2.extras import execute_values

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
)

# Proje ana dizinini Python yoluna ekle
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from db.db_config import get_connection

# Modele girecek kategorik ve sayısal sütunlar (toplam 22 özellik)
CATEGORICAL_FEATURES = [
    "gender",
    "customer_type",
    "type_of_travel",
    "travel_class",
]

NUMERIC_FEATURES = [
    "age",
    "flight_distance",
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
    "departure_delay_minutes",
    "arrival_delay_minutes",
]

ALL_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def fetch_dataframe(cur, split_name):
    """Veriyi CSV'den değil, doğrudan PostgreSQL'den 3 tablolu JOIN (VIEW) ile çeker."""
    query = """
        SELECT
            flight_id, passenger_id, gender, customer_type, age,
            type_of_travel, travel_class, flight_distance,
            inflight_wifi_service, departure_arrival_time_convenient,
            ease_of_online_booking, gate_location, food_and_drink,
            online_boarding, seat_comfort, inflight_entertainment,
            onboard_service, leg_room_service, baggage_handling,
            checkin_service, inflight_service, cleanliness,
            departure_delay_minutes, arrival_delay_minutes, satisfaction
        FROM v_ml_dataset
        WHERE dataset_split = %s
        ORDER BY flight_id;
    """
    cur.execute(query, (split_name,))
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    return pd.DataFrame(rows, columns=columns)


def build_preprocessor():
    """Sayısal ve kategorik sütunlar için ön işleme Pipeline'ı oluşturur."""
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )

    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )


def evaluate_model(name, pipeline, X_train, y_train, X_test, y_test):
    """Modeli eğitir, test eder ve tüm performans metriklerini hesaplar."""
    print(f"\n[EĞİTİM] {name} eğitiliyor...")
    t0 = time.perf_counter()
    pipeline.fit(X_train, y_train)
    train_time_sec = time.perf_counter() - t0

    y_pred = pipeline.predict(X_test)
    probas = pipeline.predict_proba(X_test)
    y_prob_positive = probas[:, 1]
    confidence_scores = np.max(probas, axis=1)

    acc = float(accuracy_score(y_test, y_pred))
    prec = float(precision_score(y_test, y_pred))
    rec = float(recall_score(y_test, y_pred))
    f1 = float(f1_score(y_test, y_pred))
    auc = float(roc_auc_score(y_test, y_prob_positive))
    error_rate = 1.0 - acc
    cm = confusion_matrix(y_test, y_pred)

    print(f"--- {name} SONUÇLARI ---")
    print(f"  Eğitim Süresi : {train_time_sec:.2f} saniye")
    print(f"  Accuracy      : {acc:.4f} (%{acc * 100:.2f})")
    print(f"  Hata Oranı    : {error_rate:.4f} (%{error_rate * 100:.2f})")
    print(f"  Precision     : {prec:.4f}")
    print(f"  Recall        : {rec:.4f}")
    print(f"  F1-Score      : {f1:.4f}")
    print(f"  ROC-AUC       : {auc:.4f}")
    print(f"  Confusion Matrix (TN={cm[0][0]}, FP={cm[0][1]}, FN={cm[1][0]}, TP={cm[1][1]})")

    return {
        "model_name": name,
        "pipeline": pipeline,
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1_score": f1,
        "roc_auc": auc,
        "error_rate": error_rate,
        "confusion_matrix": cm.tolist(),
        "train_time_sec": float(train_time_sec),
        "y_pred": y_pred,
        "confidence_scores": confidence_scores,
    }


def extract_top_features(pipeline, top_n=10):
    """Tree tabanlı modelde en etkili özellikleri (Feature Importance) çıkarır."""
    classifier = pipeline.named_steps["classifier"]
    if not hasattr(classifier, "feature_importances_"):
        return []

    feature_names = pipeline.named_steps["preprocessor"].get_feature_names_out()
    importances = classifier.feature_importances_
    pairs = sorted(
        zip(feature_names, importances), key=lambda x: x[1], reverse=True
    )[:top_n]
    return [
        {"feature": name.replace("num__", "").replace("cat__", ""), "importance": round(float(val), 4)}
        for name, val in pairs
    ]


def main():
    conn = get_connection()
    cur = conn.cursor()

    try:
        # 1. VERİYİ DOĞRUDAN POSTGRESQL'DEN ÇEKME
        print("[1/5] Veriler PostgreSQL'den SQL sorgusu ile çekiliyor...")
        t_fetch_start = time.perf_counter()
        train_df = fetch_dataframe(cur, "train")
        test_df = fetch_dataframe(cur, "test")
        db_fetch_time_ms = (time.perf_counter() - t_fetch_start) * 1000.0

        print(f"  -> Train satır sayısı: {len(train_df)}")
        print(f"  -> Test satır sayısı : {len(test_df)}")
        print(f"  -> DB'den çekme süresi: {db_fetch_time_ms:.2f} ms")
        print(
            f"  -> Tespit edilen NULL (arrival_delay_minutes): "
            f"train={train_df['arrival_delay_minutes'].isna().sum()}, "
            f"test={test_df['arrival_delay_minutes'].isna().sum()}"
        )

        # Özellikler (X) ve Hedef Değişken (y) ayrımı
        X_train = train_df[ALL_FEATURES]
        y_train = (train_df["satisfaction"] == "satisfied").astype(int)

        X_test = test_df[ALL_FEATURES]
        y_test = (test_df["satisfaction"] == "satisfied").astype(int)

        # 2. İKİ FARKLI MODELİ EĞİTME VE KARŞILAŞTIRMA
        print("\n[2/5] Ön işleme + Model eğitimleri başlıyor...")
        candidates = [
            (
                "LogisticRegression",
                Pipeline(
                    steps=[
                        ("preprocessor", build_preprocessor()),
                        ("classifier", LogisticRegression(max_iter=1000, random_state=42)),
                    ]
                ),
            ),
            (
                "RandomForestClassifier",
                Pipeline(
                    steps=[
                        ("preprocessor", build_preprocessor()),
                        (
                            "classifier",
                            RandomForestClassifier(
                                n_estimators=150,
                                max_depth=20,
                                min_samples_split=5,
                                random_state=42,
                                n_jobs=-1,
                            ),
                        ),
                    ]
                ),
            ),
        ]

        results = []
        for model_name, pipe in candidates:
            res = evaluate_model(model_name, pipe, X_train, y_train, X_test, y_test)
            results.append(res)

        # En yüksek F1-Score alan modeli kazanan seç
        best = max(results, key=lambda r: r["f1_score"])
        print(f"\n[3/5] En iyi model seçildi: {best['model_name']} (F1 = {best['f1_score']:.4f})")

        # 3. MODEL METRİKLERİNİ POSTGRESQL 'model_runs' TABLOSUNA KAYDETME
        print("\n[4/5] Model metrikleri ve test tahminleri PostgreSQL'e kaydediliyor...")

        # Önceki aktif modelleri pasif yap
        cur.execute("UPDATE model_runs SET is_active = FALSE WHERE is_active = TRUE;")

        best_run_id = None
        for res in results:
            is_best = res["model_name"] == best["model_name"]
            cur.execute(
                """
                INSERT INTO model_runs (
                    model_name, train_row_count, test_row_count,
                    accuracy, precision_score, recall_score, f1_score, roc_auc,
                    db_fetch_time_ms, train_time_sec, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING run_id;
                """,
                (
                    res["model_name"],
                    int(len(train_df)),
                    int(len(test_df)),
                    float(res["accuracy"]),
                    float(res["precision"]),
                    float(res["recall"]),
                    float(res["f1_score"]),
                    float(res["roc_auc"]),
                    float(db_fetch_time_ms),
                    float(res["train_time_sec"]),
                    bool(is_best),
                ),
            )
            run_id = cur.fetchone()[0]
            print(f"  -> '{res['model_name']}' model_runs tablosuna kaydedildi (run_id={run_id}, aktif={is_best})")
            if is_best:
                best_run_id = run_id

        # 4. KAZANAN MODELİN 25.976 TEST TAHMİNİNİ 'predictions' TABLOSUNA YAZMA
        # Tekrar çalıştırılırsa eski toplu test tahminlerini temizleyip günceller
        cur.execute("DELETE FROM predictions WHERE prediction_source = 'batch_test';")

        flight_ids = test_df["flight_id"].tolist()
        pred_rows = [
            (
                int(fid),
                int(best_run_id),
                "satisfied" if int(pred) == 1 else "neutral or dissatisfied",
                float(conf),
                "batch_test",
            )
            for fid, pred, conf in zip(flight_ids, best["y_pred"], best["confidence_scores"])
        ]

        execute_values(
            cur,
            """
            INSERT INTO predictions (
                flight_id, run_id, predicted_satisfaction, confidence_score, prediction_source
            )
            VALUES %s;
            """,
            pred_rows,
            page_size=5000,
        )
        conn.commit()
        print(f"  -> {len(pred_rows)} adet test tahmini 'predictions' tablosuna yazıldı.")

        # 5. KAZANAN MODELİ VE METADATA'YI DİSKE KAYDETME (Flask API kullanacak)
        print("\n[5/5] Eğitilmiş model diske kaydediliyor...")
        models_dir = os.path.join(BASE_DIR, "models")
        os.makedirs(models_dir, exist_ok=True)

        model_path = os.path.join(models_dir, "best_model.joblib")
        joblib.dump(best["pipeline"], model_path)

        top_features = extract_top_features(best["pipeline"], top_n=10)
        metadata = {
            "run_id": int(best_run_id),
            "model_name": best["model_name"],
            "accuracy": round(best["accuracy"], 4),
            "precision": round(best["precision"], 4),
            "recall": round(best["recall"], 4),
            "f1_score": round(best["f1_score"], 4),
            "roc_auc": round(best["roc_auc"], 4),
            "confusion_matrix": best["confusion_matrix"],
            "top_features": top_features,
        }
        metadata_path = os.path.join(models_dir, "model_metadata.json")
        with open(metadata_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        print(f"  -> Model kaydedildi   : {model_path}")
        print(f"  -> Metadata kaydedildi: {metadata_path}")

        if top_features:
            print("\nEn Etkili İlk 5 Özellik (Feature Importance):")
            for item in top_features[:5]:
                print(f"  - {item['feature']}: %{item['importance'] * 100:.2f}")

        print("\n================ AŞAMA 3 TAMAMLANDI ================")

    except Exception as e:
        conn.rollback()
        print(f"[HATA] Model eğitimi sırasında sorun oluştu: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()