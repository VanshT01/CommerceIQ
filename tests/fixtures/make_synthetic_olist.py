"""Generate a SMALL SYNTHETIC dataset with the exact Olist file layout - for CI and tests ONLY.

It exercises ingestion, dbt models and dbt tests without the Kaggle download. It is never used for any
analysis, metric, chart or report: those always come from the real dataset.

    python -m tests.fixtures.make_synthetic_olist --out /tmp/olist_fixture --orders 1500
"""
from __future__ import annotations

import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

STATES = {"SP": (-23.55, -46.63), "RJ": (-22.91, -43.17), "MG": (-19.92, -43.94), "RS": (-30.03, -51.23),
          "PR": (-25.43, -49.27), "BA": (-12.97, -38.50), "CE": (-3.73, -38.52), "PE": (-8.05, -34.88)}
CATEGORIES = {"cama_mesa_banho": "bed_bath_table", "beleza_saude": "health_beauty", "esporte_lazer": "sports_leisure",
              "informatica_acessorios": "computers_accessories", "moveis_decoracao": "furniture_decor",
              "utilidades_domesticas": "housewares"}
TS = "%Y-%m-%d %H:%M:%S"


def _id(prefix: str, i: int) -> str:
    return hashlib.md5(f"synthetic-{prefix}-{i}".encode()).hexdigest()


def generate(out: Path, n_orders: int = 1500, seed: int = 7) -> dict[str, int]:
    rng = np.random.default_rng(seed)
    out.mkdir(parents=True, exist_ok=True)
    states = list(STATES)

    zips = {s: [f"{10000 + i * 50 + k:05d}" for k in range(3)] for i, s in enumerate(states)}
    geo = [{"geolocation_zip_code_prefix": z, "geolocation_lat": round(STATES[s][0] + rng.normal(0, 0.05), 6),
            "geolocation_lng": round(STATES[s][1] + rng.normal(0, 0.05), 6), "geolocation_city": f"city_{s.lower()}",
            "geolocation_state": s} for s in states for z in zips[s] for _ in range(2)]

    n_sellers, n_products, n_people = 40, 120, int(n_orders * 0.85)
    sellers = [{"seller_id": _id("s", i), "seller_zip_code_prefix": zips[st][0], "seller_city": f"city_{st.lower()}",
                "seller_state": st} for i in range(n_sellers) for st in [states[i % 3]]]
    cats = list(CATEGORIES)
    products = [{"product_id": _id("p", i), "product_category_name": cats[i % len(cats)] if i % 25 else "",
                 "product_name_lenght": 40, "product_description_lenght": 500, "product_photos_qty": 2,
                 "product_weight_g": float(rng.integers(100, 5000)), "product_length_cm": 20.0,
                 "product_height_cm": 10.0, "product_width_cm": 15.0} for i in range(n_products)]
    people = [(_id("u", i), states[i % len(states)]) for i in range(n_people)]

    start, end = pd.Timestamp("2017-01-01"), pd.Timestamp("2018-08-31")
    span = (end - start).days
    customers, orders, items, payments, reviews = [], [], [], [], []
    for i in range(n_orders):
        uid, st = people[i % n_people]
        cid = _id("c", i)
        customers.append({"customer_id": cid, "customer_unique_id": uid, "customer_zip_code_prefix": zips[st][1],
                          "customer_city": f"city_{st.lower()}", "customer_state": st})
        purchased = start + pd.Timedelta(days=int(rng.integers(0, span)), seconds=int(rng.integers(0, 86400)))
        status = rng.choice(["delivered", "canceled", "shipped"], p=[0.93, 0.03, 0.04])
        approved = purchased + pd.Timedelta(hours=float(rng.uniform(0.2, 30)))
        carrier = approved + pd.Timedelta(days=float(rng.uniform(0.5, 4)))
        estimated = (purchased + pd.Timedelta(days=int(rng.integers(15, 30)))).normalize()
        delivered = carrier + pd.Timedelta(days=float(rng.gamma(4, 2.5)))
        orders.append({"order_id": _id("o", i), "customer_id": cid, "order_status": status,
                       "order_purchase_timestamp": purchased.strftime(TS),
                       "order_approved_at": approved.strftime(TS),
                       "order_delivered_carrier_date": carrier.strftime(TS) if status != "canceled" else "",
                       "order_delivered_customer_date": delivered.strftime(TS) if status == "delivered" else "",
                       "order_estimated_delivery_date": estimated.strftime(TS)})
        total = 0.0
        seller = sellers[int(rng.integers(0, n_sellers))]["seller_id"]
        for k in range(1, int(rng.choice([1, 1, 1, 2, 3])) + 1):
            price, freight = round(float(rng.lognormal(4.3, 0.8)), 2), round(float(rng.uniform(5, 40)), 2)
            total += price + freight
            items.append({"order_id": _id("o", i), "order_item_id": k, "product_id": products[int(rng.integers(0, n_products))]["product_id"],
                          "seller_id": seller, "shipping_limit_date": (approved + pd.Timedelta(days=5)).strftime(TS),
                          "price": price, "freight_value": freight})
        payments.append({"order_id": _id("o", i), "payment_sequential": 1,
                         "payment_type": rng.choice(["credit_card", "boleto", "voucher"], p=[0.75, 0.2, 0.05]),
                         "payment_installments": int(rng.integers(1, 8)), "payment_value": round(total, 2)})
        if status == "delivered":
            late = delivered.normalize() > estimated
            score = int(rng.choice([1, 2, 3, 4, 5], p=[0.4, 0.2, 0.15, 0.15, 0.1] if late else [0.05, 0.03, 0.1, 0.22, 0.6]))
            created = delivered.normalize() + pd.Timedelta(days=1)
            reviews.append({"review_id": _id("r", i), "order_id": _id("o", i), "review_score": score,
                            "review_comment_title": "", "review_comment_message": "ok" if score > 3 else "",
                            "review_creation_date": created.strftime(TS),
                            "review_answer_timestamp": (created + pd.Timedelta(hours=20)).strftime(TS)})

    files = {
        "olist_customers_dataset.csv": customers, "olist_geolocation_dataset.csv": geo, "olist_orders_dataset.csv": orders,
        "olist_order_items_dataset.csv": items, "olist_order_payments_dataset.csv": payments,
        "olist_order_reviews_dataset.csv": reviews, "olist_products_dataset.csv": products,
        "olist_sellers_dataset.csv": sellers,
        "product_category_name_translation.csv": [{"product_category_name": k, "product_category_name_english": v}
                                                  for k, v in CATEGORIES.items()],
    }
    for name, rows in files.items():
        pd.DataFrame(rows).to_csv(out / name, index=False, quoting=csv.QUOTE_MINIMAL)
    return {k: len(v) for k, v in files.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--orders", type=int, default=1500)
    a = ap.parse_args()
    print(generate(a.out, a.orders))
