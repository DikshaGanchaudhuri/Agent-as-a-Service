"""
Run this script once to create a demo SQLite database the SQL agent can query.

Usage:
    python scripts/seed_db.py
"""
import sqlite3
import os

db_path = os.getenv("SQLITE_DB_PATH", "./demo.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    category TEXT NOT NULL,
    price    REAL NOT NULL,
    stock    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sales (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER REFERENCES products(id),
    quantity   INTEGER NOT NULL,
    total      REAL NOT NULL,
    sale_date  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    email    TEXT UNIQUE NOT NULL,
    country  TEXT NOT NULL,
    joined   TEXT NOT NULL
);
"""

PRODUCTS = [
    ("Laptop Pro 15",     "Electronics",  1299.99,  45),
    ("Wireless Mouse",    "Electronics",    29.99, 200),
    ("Mechanical Keyboard","Electronics",   89.99, 120),
    ("Standing Desk",     "Furniture",     549.00,  30),
    ("Ergonomic Chair",   "Furniture",     399.00,  25),
    ("Python Crash Course","Books",         39.99,  80),
    ("Designing Data Apps","Books",         54.99,  60),
    ("USB-C Hub 7-port",  "Electronics",    49.99, 150),
]

SALES = [
    (1, 2, 2599.98, "2024-01-15"),
    (2, 5,  149.95, "2024-01-16"),
    (3, 3,  269.97, "2024-01-17"),
    (1, 1, 1299.99, "2024-02-01"),
    (5, 1,  399.00, "2024-02-10"),
    (6, 4,  159.96, "2024-02-12"),
    (4, 1,  549.00, "2024-03-05"),
    (8, 6,  299.94, "2024-03-18"),
    (2, 2,   59.98, "2024-03-22"),
    (7, 2,  109.98, "2024-04-02"),
]

CUSTOMERS = [
    ("Alice Johnson",  "alice@example.com",  "USA",   "2023-06-01"),
    ("Bob Smith",      "bob@example.com",    "UK",    "2023-07-15"),
    ("Chen Wei",       "chen@example.com",   "China", "2023-08-20"),
    ("Diana Müller",   "diana@example.com",  "Germany","2024-01-05"),
    ("Ethan Patel",    "ethan@example.com",  "India", "2024-02-14"),
]

with sqlite3.connect(db_path) as conn:
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT OR IGNORE INTO products (name,category,price,stock) VALUES (?,?,?,?)",
        PRODUCTS,
    )
    conn.executemany(
        "INSERT OR IGNORE INTO sales (product_id,quantity,total,sale_date) VALUES (?,?,?,?)",
        SALES,
    )
    conn.executemany(
        "INSERT OR IGNORE INTO customers (name,email,country,joined) VALUES (?,?,?,?)",
        CUSTOMERS,
    )

print(f" Demo database created at: {db_path}")
print("    Tables: products, sales, customers")
print("    Try asking the SQL agent:")
print("      'Show me the top 3 products by total revenue'")
print("      'How many customers are from each country?'")
