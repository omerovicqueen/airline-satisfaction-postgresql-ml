import os
import sys
import time
import pandas as pd
from psycopg2.extras import execute_values

# Proje ana dizinini Python arama yoluna ekle
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from db.db_config import get_connection


def init_schema(cur):
    """schema.sql dosyasını çalıştırarak tabloları ve indeksleri oluşturur."""
    schema_path = os.path.join(BASE_DIR, "db", "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        cur.execute(f.read())
    print("[OK] Veritabanı şeması, indeksler ve VIEW hazır.")


def load_csv_to_db(cur, csv_path, split_name, chunk_size=5000):
    """Tek bir CSV dosyasını 3 normalize tabloya toplu (batch) olarak yükler."""
    print(f"\n[BİLGİ] '{csv_path}' okunuyor (split='{split_name}')...")
    df = pd.read_csv(csv_path)
    total_rows = len(df)
    print(f"[BİLGİ] Toplam {total_rows} satır bulundu. Yükleme başlıyor...")

    for start in range(0, total_rows, chunk_size):
        end = min(start + chunk_size, total_rows)
        chunk = df.iloc[start:end]

        # 1. passengers tablosuna toplu ekleme
        passenger_rows = [
            (
                int(row["id"]),
                str(row["Gender"]),
                str(row["Customer Type"]),
                int(row["Age"]),
            )
            for _, row in chunk.iterrows()
        ]
        execute_values(
            cur,
            """
            INSERT INTO passengers (passenger_id, gender, customer_type, age)
            VALUES %s
            ON CONFLICT (passenger_id) DO NOTHING
            """,
            passenger_rows,
            page_size=chunk_size,
        )

        # 2. flights tablosuna toplu ekleme ve üretilen flight_id'leri geri alma
        flight_rows = [
            (
                int(row["id"]),
                str(row["Type of Travel"]),
                str(row["Class"]),
                int(row["Flight Distance"]),
                int(row["Departure Delay in Minutes"]),
                None if pd.isna(row["Arrival Delay in Minutes"]) else float(row["Arrival Delay in Minutes"]),
                str(row["satisfaction"]),
                split_name,
            )
            for _, row in chunk.iterrows()
        ]
        returned_flights = execute_values(
            cur,
            """
            INSERT INTO flights (
                passenger_id, type_of_travel, travel_class, flight_distance,
                departure_delay_minutes, arrival_delay_minutes, satisfaction, dataset_split
            )
            VALUES %s
            RETURNING flight_id, passenger_id
            """,
            flight_rows,
            page_size=chunk_size,
            fetch=True,
        )

        # Her passenger_id için PostgreSQL'in ürettiği flight_id eşleştirmesi
        pid_to_fid = {pid: fid for fid, pid in returned_flights}

        # 3. service_ratings tablosuna 1-to-1 ilişkili ekleme
        rating_rows = [
            (
                pid_to_fid[int(row["id"])],
                int(row["Inflight wifi service"]),
                int(row["Departure/Arrival time convenient"]),
                int(row["Ease of Online booking"]),
                int(row["Gate location"]),
                int(row["Food and drink"]),
                int(row["Online boarding"]),
                int(row["Seat comfort"]),
                int(row["Inflight entertainment"]),
                int(row["On-board service"]),
                int(row["Leg room service"]),
                int(row["Baggage handling"]),
                int(row["Checkin service"]),
                int(row["Inflight service"]),
                int(row["Cleanliness"]),
            )
            for _, row in chunk.iterrows()
        ]
        execute_values(
            cur,
            """
            INSERT INTO service_ratings (
                flight_id, inflight_wifi_service, departure_arrival_time_convenient,
                ease_of_online_booking, gate_location, food_and_drink, online_boarding,
                seat_comfort, inflight_entertainment, onboard_service, leg_room_service,
                baggage_handling, checkin_service, inflight_service, cleanliness
            )
            VALUES %s
            """,
            rating_rows,
            page_size=chunk_size,
        )

        print(f"  -> {split_name}: {end}/{total_rows} satır yüklendi...")


def main():
    start_time = time.time()
    conn = get_connection()
    cur = conn.cursor()

    try:
        # 1. Şemayı oluştur
        init_schema(cur)
        conn.commit()

        # 2. Veri daha önce yüklendiyse tekrar yüklemeyi önle
        cur.execute("SELECT COUNT(*) FROM passengers;")
        existing_count = cur.fetchone()[0]
        if existing_count > 0:
            print(f"[UYARI] Veritabanında zaten {existing_count} yolcu kaydı var. Yükleme atlandı.")
            return

        # 3. train.csv ve test.csv dosyalarını yükle
        train_csv = os.path.join(BASE_DIR, "data", "train.csv")
        test_csv = os.path.join(BASE_DIR, "data", "test.csv")

        load_csv_to_db(cur, train_csv, "train")
        load_csv_to_db(cur, test_csv, "test")

        # 4. Yeni canlı kayıtlar için passenger_id sayacını güncelle
        cur.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('passengers', 'passenger_id'),
                COALESCE((SELECT MAX(passenger_id) FROM passengers), 1)
            );
            """
        )

        conn.commit()

        # 5. Doğrulama özeti
        elapsed = time.time() - start_time
        cur.execute("SELECT dataset_split, COUNT(*) FROM flights GROUP BY dataset_split;")
        split_counts = cur.fetchall()
        cur.execute("SELECT COUNT(*) FROM flights WHERE arrival_delay_minutes IS NULL;")
        null_count = cur.fetchone()[0]

        print("\n================ YÜKLEME TAMAMLANDI ================")
        print(f"Toplam Süre: {elapsed:.2f} saniye")
        for split_name, cnt in split_counts:
            print(f"  - {split_name} kayıt sayısı: {cnt}")
        print(f"  - arrival_delay_minutes NULL sayısı: {null_count}")
        print("====================================================")

    except Exception as e:
        conn.rollback()
        print(f"[HATA] Yükleme sırasında sorun oluştu: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()