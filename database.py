"""
Модуль работы с SQLite.

Класс DatabaseManager инкапсулирует подключение, транзакции и CRUD-операции.
Используется контекстный менеджер `with` для автоматического commit/rollback/close.

• Безопасность: строго параметризованные запросы, никаких f-строк в SQL.
• Логирование: print в каждом методе (можно заменить на logging).
• Совместимость: Python 3.9+.
"""
from __future__ import annotations
import sqlite3
import csv
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


class DatabaseManager:
    def __init__(self, db_path: str, detect_types: int = 0):
        self.db_path = db_path
        self.conn: Optional[sqlite3.Connection] = None
        self.detect_types = detect_types

    # ---------- Контекстный менеджер ----------
    def __enter__(self) -> "DatabaseManager":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.conn is None:
            return
        if exc is None:
            print("[DB] COMMIT")
            self.conn.commit()
        else:
            print(f"[DB] ROLLBACK из-за ошибки: {exc}")
            self.conn.rollback()
        self.close()

    # ---------- Базовые операции подключения ----------
    def connect(self) -> None:
        if self.conn is not None:
            return
        print(f"[DB] Подключение к {self.db_path}")
        self.conn = sqlite3.connect(self.db_path, detect_types=self.detect_types)
        self.conn.row_factory = sqlite3.Row  # возврат строк как словарей
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        if self.conn is not None:
            print("[DB] Закрытие соединения")
            self.conn.close()
            self.conn = None

    # ---------- Утилиты ----------
    def execute(self, sql: str, params: Sequence[Any] | None = None) -> sqlite3.Cursor:
        assert self.conn is not None, "Нет активного соединения"
        print("[DB] SQL:", sql, "| params:", tuple(params or ()))
        cur = self.conn.cursor()
        cur.execute(sql, params or [])
        return cur

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]):
        assert self.conn is not None, "Нет активного соединения"
        print("[DB] SQL many:", sql)
        cur = self.conn.cursor()
        cur.executemany(sql, seq_of_params)
        return cur

    def query_all(self, sql: str, params: Sequence[Any] | None = None) -> List[Dict[str, Any]]:
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

    # ---------- Схема/служебные ----------
    def table_exists(self, table_name: str) -> bool:
        sql = "SELECT name FROM sqlite_master WHERE type='table' AND name=?;"
        return bool(self.query_all(sql, (table_name,)))

    def create_table_imdb(self) -> None:
        sql = """
        CREATE TABLE IF NOT EXISTS imdb_movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            year INTEGER,
            genre TEXT,
            country TEXT,
            director TEXT,
            rating REAL,
            votes INTEGER,
            link TEXT,
            UNIQUE(title, year) ON CONFLICT IGNORE
        );
        """
        self.execute(sql)

    def vacuum(self) -> None:
        # VACUUM должен выполняться вне активной транзакции — сначала commit
        assert self.conn is not None, "Нет активного соединения"
        print("[DB] VACUUM")
        self.conn.commit()
        self.conn.execute("VACUUM;")

    # ---------- CRUD-обёртки ----------
    def insert_record(self, table_name: str, data: Dict[str, Any]) -> int:
        cols = ", ".join(data.keys())
        placeholders = ", ".join(["?"] * len(data))
        sql = f"INSERT INTO {table_name} ({cols}) VALUES ({placeholders});"
        cur = self.execute(sql, tuple(data.values()))
        return cur.lastrowid

    def insert_many(self, table_name: str, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        cols = list(rows[0].keys())
        placeholders = ", ".join(["?"] * len(cols))
        sql = f"INSERT INTO {table_name} ({', '.join(cols)}) VALUES ({placeholders});"
        params = [tuple(r[c] for c in cols) for r in rows]
        cur = self.executemany(sql, params)
        return cur.rowcount if cur.rowcount is not None else 0

    def select_records(
        self,
        table_name: str,
        columns: str = "*",
        where_clause: Optional[str] = None,
        params: Sequence[Any] | None = None,
        order_by: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        sql = f"SELECT {columns} FROM {table_name}"
        if where_clause:
            sql += f" WHERE {where_clause}"
        if order_by:
            sql += f" ORDER BY {order_by}"
        if limit is not None:
            sql += f" LIMIT {limit}"
        sql += ";"
        return self.query_all(sql, params)

    def update_records(
        self,
        table_name: str,
        data: Dict[str, Any],
        where_clause: str,
        params: Sequence[Any],
    ) -> int:
        set_part = ", ".join([f"{k} = ?" for k in data.keys()])
        sql = f"UPDATE {table_name} SET {set_part} WHERE {where_clause};"
        values = list(data.values()) + list(params)
        cur = self.execute(sql, values)
        return cur.rowcount or 0

    def delete_records(self, table_name: str, where_clause: str, params: Sequence[Any]) -> int:
        sql = f"DELETE FROM {table_name} WHERE {where_clause};"
        cur = self.execute(sql, params)
        return cur.rowcount or 0

    def count_records(self, table_name: str) -> int:
        sql = f"SELECT COUNT(*) AS cnt FROM {table_name};"
        res = self.query_all(sql)
        return int(res[0]["cnt"]) if res else 0

    # ---------- Импорт CSV в imdb_movies ----------
    def import_imdb_csv(self, csv_path: str) -> int:
        """Ожидаемый CSV: колонки в любом порядке, но должны совпасть по именам
        или быть сопоставимы с: title, year, genre, country, director, rating, votes, link
        """
        self.create_table_imdb()
        rows: List[Dict[str, Any]] = []
        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Универсальное сопоставление полей
            def norm(s: str) -> str:
                return s.strip().lower()
            mapping = {norm(k): k for k in reader.fieldnames or []}

            def get(row: Dict[str, Any], key_variants: Tuple[str, ...]) -> Any:
                for kv in key_variants:
                    if kv in mapping:
                        return row[mapping[kv]]
                return None

            for r in reader:
                item = {
                    "title": get(r, ("title", "название", "film", "movie")),
                    "year": int(get(r, ("year", "год", "release_year")) or 0) or None,
                    "genre": get(r, ("genre", "жанр")),
                    "country": get(r, ("country", "страна")),
                    "director": get(r, ("director", "режиссёр", "режиссер")),
                    "rating": float(get(r, ("rating", "рейтинг")) or 0) or None,
                    "votes": int(get(r, ("votes", "голоса", "num_votes")) or 0) or None,
                    "link": get(r, ("link", "ссылка", "url")),
                }
                rows.append(item)
        inserted = self.insert_many("imdb_movies", rows)
        print(f"[DB] Импортировано записей: {inserted}")
        return inserted
