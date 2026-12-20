import os
import sys
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from db.db_config import get_connection


def run_explain(cur, sql, params=None, use_indexes=True):
    """PostgreSQL EXPLAIN (ANALYZE, FORMAT JSON) ile gerçek sorgu planı ve süresini ölçer."""
    if use_indexes:
        cur.execute("SET LOCAL enable_indexscan = on; SET LOCAL enable_bitmapscan = on;")
    else:
        cur.execute("SET LOCAL enable_indexscan = off; SET LOCAL enable_bitmapscan = off;")

    cur.execute(f"EXPLAIN (ANALYZE, FORMAT JSON) {sql}", params)
    raw = cur.fetchone()[0]
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    plan = parsed[0]
    return plan["Execution Time"], plan["Plan"]["Node Type"]


def main():
    conn = get_connection()
    cur = conn.cursor()

    tests = [
        (
            "Test 1: Tekil Yolcu + 3 Tablo JOIN (Canlı Sorgu)",
            "SELECT * FROM v_ml_dataset WHERE passenger_id = %s;",
            (70172,),
        ),
        (
            "Test 2: Bileşik İndeksli Analitik Filtre (Eco Plus + Satisfied)",
            "SELECT COUNT(*) FROM flights WHERE travel_class = %s AND satisfaction = %s;",
            ("Eco Plus", "satisfied"),
        ),
        (
            "Test 3: Toplu ML Eğitim Verisi Çekme (103.904 Satır - 3 Tablo JOIN)",
            "SELECT * FROM v_ml_dataset WHERE dataset_split = %s;",
            ("train",),
        ),
    ]

    print("========== POSTGRESQL İNDEKS & VERİ YAPISI PERFORMANS TESTİ ==========\n")
    try:
        for title, sql, params in tests:
            # İndeksli ölçüm
            t_idx, node_idx = run_explain(cur, sql, params, use_indexes=True)
            conn.rollback()

            # İndekssiz (Seq Scan) ölçüm
            t_no_idx, node_no_idx = run_explain(cur, sql, params, use_indexes=False)
            conn.rollback()

            speedup = (t_no_idx / t_idx) if t_idx > 0 else 0
            print(f"{title}")
            print(f"  - İndeksli  : {t_idx:8.3f} ms  (Plan: {node_idx})")
            print(f"  - İndekssiz : {t_no_idx:8.3f} ms  (Plan: {node_no_idx})")
            print(f"  - Hızlanma  : {speedup:.2f}x\n")

        print("NOT: Bu rakamları Proje Raporu Bölüm 6 ve Medium yazısı için mutlaka kaydet!")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()