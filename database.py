import sqlite3
from pathlib import Path
from typing import Optional


class DB:
    def __init__(self, path: str):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.init()

    def init(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            balance INTEGER NOT NULL DEFAULT 0,
            purchases INTEGER NOT NULL DEFAULT 0,
            total_topup INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_code TEXT NOT NULL,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            key TEXT NOT NULL UNIQUE,
            sold_to INTEGER,
            sold_at TEXT
        );

        CREATE TABLE IF NOT EXISTS deposits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            approved_at TEXT
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            key_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        self.seed()
        self.conn.commit()

    def seed(self):
        count = self.conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count:
            return
        products = [
            ("ff", "DRIP CLIENT • 7 Ngày", 100000),
            ("ff", "DRIP CLIENT • 31 Ngày", 200000),
            ("ff", "FLUORITE • 7 Ngày", 170000),
            ("ff", "FLUORITE • 31 Ngày", 300000),
            ("ff", "MIGUL LITE • 7 Ngày", 160000),
            ("ff", "MIGUL LITE • 31 Ngày", 370000),
            ("ff", "MIGUL PRO • 7 Ngày", 220000),
            ("ff", "MIGUL PRO • 31 Ngày", 470000),
            ("ff", "FL0RK FF • Menu rời • 30 Ngày", 210000),
            ("lq", "Liên Quân • 1 Tháng", 150000),
        ]
        self.conn.executemany(
            "INSERT INTO products(game_code,name,price) VALUES(?,?,?)",
            products
        )

    def ensure_user(self, user_id: int, name: str):
        self.conn.execute(
            """INSERT INTO users(id,name) VALUES(?,?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name""",
            (user_id, name)
        )
        self.conn.commit()

    def user(self, user_id: int):
        row = self.conn.execute(
            "SELECT * FROM users WHERE id=?", (user_id,)
        ).fetchone()
        if row is None:
            self.ensure_user(user_id, "User")
            row = self.conn.execute(
                "SELECT * FROM users WHERE id=?", (user_id,)
            ).fetchone()
        return row

    def products(self, game_code: str):
        return self.conn.execute(
            "SELECT * FROM products WHERE game_code=? AND active=1 ORDER BY id",
            (game_code,)
        ).fetchall()

    def all_products(self):
        return self.conn.execute(
            "SELECT * FROM products WHERE active=1 ORDER BY id"
        ).fetchall()

    def product(self, pid: int):
        return self.conn.execute(
            "SELECT * FROM products WHERE id=?", (pid,)
        ).fetchone()

    def stock_count(self, pid: int):
        return self.conn.execute(
            "SELECT COUNT(*) FROM keys WHERE product_id=? AND sold_to IS NULL",
            (pid,)
        ).fetchone()[0]

    def add_key(self, pid: int, key: str):
        self.conn.execute(
            "INSERT INTO keys(product_id,key) VALUES(?,?)", (pid, key)
        )
        self.conn.commit()

    def buy(self, user_id: int, pid: int):
        self.ensure_user(user_id, "User")
        p = self.product(pid)
        if not p:
            return {"status": "no_stock"}
        user = self.user(user_id)

        if user["balance"] < p["price"]:
            return {
                "status": "insufficient",
                "price": p["price"],
                "balance": user["balance"],
            }

        try:
            self.conn.execute("BEGIN IMMEDIATE")
            key_row = self.conn.execute(
                "SELECT * FROM keys WHERE product_id=? AND sold_to IS NULL "
                "ORDER BY id LIMIT 1",
                (pid,)
            ).fetchone()
            if not key_row:
                self.conn.rollback()
                return {"status": "no_stock"}

            new_balance = user["balance"] - p["price"]
            self.conn.execute(
                "UPDATE users SET balance=?, purchases=purchases+1 WHERE id=?",
                (new_balance, user_id)
            )
            self.conn.execute(
                "UPDATE keys SET sold_to=?, sold_at=CURRENT_TIMESTAMP WHERE id=?",
                (user_id, key_row["id"])
            )
            self.conn.execute(
                "INSERT INTO orders(user_id,product_id,key_id,amount) VALUES(?,?,?,?)",
                (user_id, pid, key_row["id"], p["price"])
            )
            self.conn.commit()

            return {
                "status": "ok",
                "product_name": p["name"],
                "price": p["price"],
                "balance": new_balance,
                "key": key_row["key"],
            }
        except Exception:
            self.conn.rollback()
            raise

    def create_deposit(self, user_id: int, amount: int):
        cur = self.conn.execute(
            "INSERT INTO deposits(user_id,amount) VALUES(?,?)",
            (user_id, amount)
        )
        self.conn.commit()
        return cur.lastrowid

    def deposit_history(self, user_id: int, limit=10):
        return self.conn.execute(
            "SELECT * FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()

    def approve_deposit(self, dep_id: int):
        row = self.conn.execute(
            "SELECT * FROM deposits WHERE id=?", (dep_id,)
        ).fetchone()
        if not row:
            return {"status": "not_found"}
        if row["status"] != "pending":
            return {"status": "already"}

        self.conn.execute("BEGIN IMMEDIATE")
        self.conn.execute(
            "UPDATE deposits SET status='approved', approved_at=CURRENT_TIMESTAMP WHERE id=?",
            (dep_id,)
        )
        self.conn.execute(
            "UPDATE users SET balance=balance+?, total_topup=total_topup+? WHERE id=?",
            (row["amount"], row["amount"], row["user_id"])
        )
        self.conn.commit()
        balance = self.user(row["user_id"])["balance"]
        return {
            "status": "ok",
            "user_id": row["user_id"],
            "amount": row["amount"],
            "balance": balance,
        }

    def add_balance(self, user_id: int, amount: int):
        self.ensure_user(user_id, "User")
        self.conn.execute(
            "UPDATE users SET balance=balance+?, total_topup=total_topup+? WHERE id=?",
            (amount, amount, user_id)
        )
        self.conn.commit()
        return self.user(user_id)["balance"]

    def topup_top(self, limit=10):
        return self.conn.execute(
            """SELECT name,total_topup FROM users
               WHERE total_topup > 0
               ORDER BY total_topup DESC LIMIT ?""",
            (limit,)
        ).fetchall()
