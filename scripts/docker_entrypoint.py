import os
import sys
import time
import subprocess

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from db.db_config import get_connection


def wait_for_db(max_retries=20, delay=2):
    """PostgreSQL servisinin bağlantıları kabul etmesini bekler."""
    for attempt in range(1, max_retries + 1):
        try:
            conn = get_connection()
            conn.close()
            print("[DOCKER] PostgreSQL bağlantısı başarılı!")
            return
        except Exception as e:
            print(f"[DOCKER] PostgreSQL bekleniyor ({attempt}/{max_retries}): {e}")
            time.sleep(delay)
    raise RuntimeError("PostgreSQL servisine bağlanılamadı!")


def needs_training():
    """Veritabanında aktif model yoksa veya .joblib dosyası eksikse True döner."""
    model_path = os.path.join(BASE_DIR, "models", "best_model.joblib")
    if not os.path.exists(model_path):
        return True
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM model_runs WHERE is_active = TRUE;")
        return cur.fetchone()[0] == 0
    finally:
        cur.close()
        conn.close()


def main():
    wait_for_db()

    # 1. Şema oluşturma ve CSV yükleme (veri zaten varsa otomatik atlar)
    print("[DOCKER] Veritabanı şeması ve veri seti kontrol ediliyor...")
    subprocess.run(
        [sys.executable, os.path.join(BASE_DIR, "scripts", "load_data.py")],
        check=True,
    )

    # 2. ML modeli eğitimi (model zaten varsa otomatik atlar)
    if needs_training():
        print("[DOCKER] ML modelleri eğitiliyor ve sonuçlar PostgreSQL'e yazılıyor...")
        subprocess.run(
            [sys.executable, os.path.join(BASE_DIR, "scripts", "train_model.py")],
            check=True,
        )
    else:
        print("[DOCKER] Aktif ML modeli zaten hazır, eğitim adımı atlandı.")

    # 3. Uygulamayı Gunicorn ile başlat (PID 1 devralır)
    port = os.getenv("PORT", "5000")
    print(f"[DOCKER] Flask API & Frontend Gunicorn ile başlatılıyor (0.0.0.0:{port})...")
    os.execvp(
        "gunicorn",
        [
            "gunicorn",
            "--bind",
            f"0.0.0.0:{port}",
            "--workers",
            "1",
            "--threads",
            "4",
            "--timeout",
            "120",
            "app:app",
        ],
    )


if __name__ == "__main__":
    main()