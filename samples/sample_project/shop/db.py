# Deliberately insecure demo code for Code Bandit AI.
import sqlite3

DB_PASSWORD = "Sup3rS3cret!"


def find_product(name):
    conn = sqlite3.connect("shop.db")
    cursor = conn.execute(f"SELECT * FROM products WHERE name = '{name}'")
    return cursor.fetchall()
