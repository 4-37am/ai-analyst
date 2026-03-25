from __future__ import annotations

import csv
import hashlib
import json
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "analytics.db"

COUNTRIES = [
    "Germany",
    "France",
    "Spain",
    "Italy",
    "Netherlands",
    "Poland",
    "United Kingdom",
    "United States",
]
PAYMENT_METHODS = ["card", "paypal", "apple_pay", "google_pay"]
PLATFORMS = ["ios", "android", "web"]
MANUFACTURERS = {
    "ios": ["Apple"],
    "android": ["Samsung", "Xiaomi", "Huawei"],
    "web": ["Dell", "HP", "Lenovo", "Apple"],
}
UTM_SOURCES = ["google", "facebook", "instagram", "email", "organic", "affiliate"]
EVENTS = [
    "start_session",
    "page_view",
    "search_click",
    "item_click",
    "checkout_click",
    "payment_click",
    "end_session",
]
SCREENS = ["main", "search_results", "pdp", "basket", "checkout"]
ITEM_IDS = [hashlib.sha256(f"item-{i}".encode("utf-8")).hexdigest()[:12] for i in range(1, 201)]


def random_dt(start: datetime, end: datetime) -> datetime:
    delta = end - start
    seconds = int(delta.total_seconds())
    return start + timedelta(seconds=random.randint(0, max(seconds, 1)))


def weighted_choice(options: list[tuple[str, float]]) -> str:
    values, weights = zip(*options)
    return random.choices(values, weights=weights, k=1)[0]


def make_users(count: int) -> list[dict[str, str]]:
    now = datetime.now()
    start = now - timedelta(days=180)
    users = []
    for i in range(1, count + 1):
        registration = random_dt(start, now - timedelta(days=1))
        last_activity = random_dt(registration, now)
        user_id = hashlib.sha256(f"user-{i}".encode("utf-8")).hexdigest()[:16]
        users.append(
            {
                "user_id": user_id,
                "country": random.choice(COUNTRIES),
                "registration_date": registration.date().isoformat(),
                "last_activity_date": last_activity.date().isoformat(),
            }
        )
    return users


def make_transactions(count: int, users: list[dict[str, str]]) -> list[dict[str, str | float]]:
    now = datetime.now()
    start = now - timedelta(days=120)
    transactions = []
    user_ids = [user["user_id"] for user in users]
    for i in range(1, count + 1):
        platform = weighted_choice([("ios", 0.28), ("android", 0.42), ("web", 0.30)])
        manufacturer = random.choice(MANUFACTURERS[platform])
        ts = random_dt(start, now)
        amount = round(random.uniform(4.5, 350.0), 2)
        transaction_id = hashlib.sha256(f"transaction-{i}".encode("utf-8")).hexdigest()[:20]
        transactions.append(
            {
                "transaction_id": transaction_id,
                "user_id": random.choice(user_ids),
                "transaction_timestamp": ts.isoformat(sep=" ", timespec="seconds"),
                "gmv_eur": amount,
                "payment_method": weighted_choice(
                    [("card", 0.50), ("paypal", 0.20), ("apple_pay", 0.15), ("google_pay", 0.15)]
                ),
                "device_platform": platform,
                "device_manufacturer": manufacturer,
            }
        )
    return transactions


def make_orders(transactions: list[dict[str, str | float]]) -> list[dict[str, str | float]]:
    orders: list[dict[str, str | float]] = []
    for index, transaction in enumerate(transactions, start=1):
        order_id = hashlib.sha256(f"order-{index}".encode("utf-8")).hexdigest()[:20]
        item_count = random.randint(1, 4)
        items = random.sample(ITEM_IDS, k=item_count)
        orders.append(
            {
                "order_id": order_id,
                "order_timestamp": str(transaction["transaction_timestamp"]),
                "user_id": str(transaction["user_id"]),
                "gmv_eur": float(transaction["gmv_eur"]),
                "items": json.dumps(items),
                "transaction_id": str(transaction["transaction_id"]),
            }
        )
    return orders


def generate_session(user_id: str, base_time: datetime) -> list[dict[str, str]]:
    platform = weighted_choice([("ios", 0.30), ("android", 0.45), ("web", 0.25)])
    manufacturer = random.choice(MANUFACTURERS[platform])
    source = weighted_choice(
        [
            ("organic", 0.30),
            ("google", 0.20),
            ("facebook", 0.15),
            ("instagram", 0.10),
            ("email", 0.15),
            ("affiliate", 0.10),
        ]
    )
    session_item_id = random.choice(ITEM_IDS)

    flow = [("start_session", "main"), ("page_view", "main")]
    if random.random() < 0.65:
        flow.append(("search_click", "search_results"))
        flow.append(("page_view", "search_results"))
    if random.random() < 0.72:
        flow.append(("item_click", "pdp"))
        flow.append(("page_view", "pdp"))
    if random.random() < 0.45:
        flow.append(("checkout_click", "basket"))
        flow.append(("page_view", "basket"))
    if random.random() < 0.28:
        flow.append(("payment_click", "checkout"))
        flow.append(("page_view", "checkout"))
    flow.append(("end_session", random.choice(SCREENS)))

    events = []
    current = base_time
    for event_name, screen_name in flow:
        current += timedelta(seconds=random.randint(8, 180))
        events.append(
            {
                "event_name": event_name,
                "screen_name": screen_name,
                "event_timestamp": current.isoformat(sep=" ", timespec="seconds"),
                "user_id": user_id,
                "item_id": session_item_id if screen_name == "pdp" else None,
                "device_platform": platform,
                "device_manufacturer": manufacturer,
                "utm_source": source,
            }
        )
    return events


def make_events(target_count: int, user_ids: list[str]) -> list[dict[str, str]]:
    now = datetime.now()
    start = now - timedelta(days=90)
    events: list[dict[str, str]] = []
    while len(events) < target_count:
        user_id = random.choice(user_ids)
        session_start = random_dt(start, now)
        events.extend(generate_session(user_id, session_start))
    return events[:target_count]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_sqlite(users: list[dict], transactions: list[dict], orders: list[dict], events: list[dict]) -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript(
        """
        create table dim_users (
            user_id text primary key,
            country text not null,
            registration_date text not null,
            last_activity_date text not null
        );

        create table f_transactions (
            transaction_id text primary key,
            user_id text not null,
            transaction_timestamp text not null,
            gmv_eur real not null,
            payment_method text not null,
            device_platform text not null,
            device_manufacturer text not null,
            foreign key (user_id) references dim_users(user_id)
        );

        create table f_orders (
            order_id text primary key,
            order_timestamp text not null,
            user_id text not null,
            gmv_eur real not null,
            items text not null,
            transaction_id text not null,
            foreign key (user_id) references dim_users(user_id),
            foreign key (transaction_id) references f_transactions(transaction_id)
        );

        create table f_events (
            event_name text not null,
            screen_name text not null,
            event_timestamp text not null,
            user_id text not null,
            item_id text,
            device_platform text not null,
            device_manufacturer text not null,
            utm_source text not null,
            foreign key (user_id) references dim_users(user_id)
        );

        create index idx_events_ts on f_events(event_timestamp);
        create index idx_events_user on f_events(user_id);
        create index idx_events_name on f_events(event_name);
        create index idx_transactions_ts on f_transactions(transaction_timestamp);
        create index idx_transactions_user on f_transactions(user_id);
        create index idx_orders_ts on f_orders(order_timestamp);
        create index idx_orders_user on f_orders(user_id);
        create index idx_orders_transaction on f_orders(transaction_id);
        """
    )

    cur.executemany(
        """
        insert into dim_users (user_id, country, registration_date, last_activity_date)
        values (:user_id, :country, :registration_date, :last_activity_date)
        """,
        users,
    )
    cur.executemany(
        """
        insert into f_transactions (
            transaction_id, user_id, transaction_timestamp, gmv_eur, payment_method, device_platform, device_manufacturer
        ) values (
            :transaction_id, :user_id, :transaction_timestamp, :gmv_eur, :payment_method, :device_platform, :device_manufacturer
        )
        """,
        transactions,
    )
    cur.executemany(
        """
        insert into f_orders (
            order_id, order_timestamp, user_id, gmv_eur, items, transaction_id
        ) values (
            :order_id, :order_timestamp, :user_id, :gmv_eur, :items, :transaction_id
        )
        """,
        orders,
    )
    cur.executemany(
        """
        insert into f_events (
            event_name, screen_name, event_timestamp, user_id, item_id, device_platform, device_manufacturer, utm_source
        ) values (
            :event_name, :screen_name, :event_timestamp, :user_id, :item_id, :device_platform, :device_manufacturer, :utm_source
        )
        """,
        events,
    )

    conn.commit()
    conn.close()


def main() -> None:
    random.seed(42)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    users = make_users(500)
    transactions = make_transactions(1000, users)
    orders = make_orders(transactions)
    events = make_events(2500, user_ids=[user["user_id"] for user in users])

    write_csv(DATA_DIR / "dim_users.csv", users, ["user_id", "country", "registration_date", "last_activity_date"])
    write_csv(
        DATA_DIR / "f_transactions.csv",
        transactions,
        [
            "transaction_id",
            "user_id",
            "transaction_timestamp",
            "gmv_eur",
            "payment_method",
            "device_platform",
            "device_manufacturer",
        ],
    )
    write_csv(
        DATA_DIR / "f_orders.csv",
        orders,
        [
            "order_id",
            "order_timestamp",
            "user_id",
            "gmv_eur",
            "items",
            "transaction_id",
        ],
    )
    write_csv(
        DATA_DIR / "f_events.csv",
        events,
        [
            "event_name",
            "screen_name",
            "event_timestamp",
            "user_id",
            "item_id",
            "device_platform",
            "device_manufacturer",
            "utm_source",
        ],
    )
    build_sqlite(users, transactions, orders, events)

    print(
        f"Generated {len(users)} users, {len(transactions)} transactions, "
        f"{len(orders)} orders, {len(events)} events"
    )
    print(f"SQLite database: {DB_PATH}")


if __name__ == "__main__":
    main()
