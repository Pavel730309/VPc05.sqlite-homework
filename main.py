"""
CLI-утилита для работы с базой фильмов IMDb (SQLite).

Функции, покрывающие домашнее задание:
1) Поиск фильма по СЛОВУ в названии (LIKE)
2) Топ-10 фильмов после 2015 года по рейтингу
3) Сравнение '=' и LIKE на примере точного/неточного совпадения
4) Удаление фильмов старше 2005 года + VACUUM

Дополнительно:
• Импорт CSV в таблицу imdb_movies
• Поиск по жанру, добавление нового фильма, счётчик записей
• Красивый вывод таблиц в консоль
"""
from __future__ import annotations
import os
from typing import Any, Dict, List
from database import DatabaseManager

DB_PATH = "base.db"

# ---------- Утилиты вывода ----------

def print_table(rows: List[Dict[str, Any]], limit: int | None = None) -> None:
    if not rows:
        print("(нет данных)")
        return
    if limit is not None:
        rows = rows[:limit]
    cols = list(rows[0].keys())
    # ширины
    widths = {c: max(len(str(c)), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    sep = "+" + "+".join("-" * (widths[c] + 2) for c in cols) + "+"
    print(sep)
    print("| " + " | ".join(f"{c:{widths[c]}}" for c in cols) + " |")
    print(sep)
    for r in rows:
        print("| " + " | ".join(f"{str(r.get(c, '')):{widths[c]}}" for c in cols) + " |")
    print(sep)

# ---------- Действия ----------

def ensure_schema() -> None:
    with DatabaseManager(DB_PATH) as db:
        db.create_table_imdb()


def action_import_csv() -> None:
    path = input("Введите путь к CSV (например, imdb_top_250.csv): ").strip()
    if not os.path.isfile(path):
        print("Файл не найден")
        return
    with DatabaseManager(DB_PATH) as db:
        inserted = db.import_imdb_csv(path)
        print(f"Импорт завершён. Добавлено строк: {inserted}")


def action_search_by_genre() -> None:
    genre = input("Жанр (напр. Thriller): ").strip()
    with DatabaseManager(DB_PATH) as db:
        rows = db.select_records(
            table_name="imdb_movies",
            where_clause="genre LIKE ?",
            params=(f"%{genre}%",),
            columns="id, title, year, genre, rating, votes",
            order_by="rating DESC, votes DESC"
        )
    print_table(rows)


def action_search_by_title_word() -> None:
    word = input("Слово/фрагмент в названии: ").strip()
    with DatabaseManager(DB_PATH) as db:
        rows = db.select_records(
            table_name="imdb_movies",
            where_clause="title LIKE ?",
            params=(f"%{word}%",),
            columns="id, title, year, rating, votes",
            order_by="rating DESC, votes DESC"
        )
    print_table(rows)


def action_top10_after_2015() -> None:
    with DatabaseManager(DB_PATH) as db:
        rows = db.select_records(
            table_name="imdb_movies",
            where_clause="year > ? AND rating IS NOT NULL",
            params=(2015,),
            columns="title, year, rating, votes",
            order_by="rating DESC, votes DESC",
            limit=10,
        )
    print_table(rows)


def action_compare_equals_vs_like() -> None:
    title = input("Введите ТИПОВОЕ название для сравнения (= vs LIKE): ").strip()
    with DatabaseManager(DB_PATH) as db:
        exact = db.select_records(
            table_name="imdb_movies",
            where_clause="title = ?",
            params=(title,),
            columns="title, year, rating, votes",
        )
        like_ = db.select_records(
            table_name="imdb_movies",
            where_clause="title LIKE ?",
            params=(f"%{title}%",),
            columns="title, year, rating, votes",
            order_by="rating DESC, votes DESC",
        )
    print("\nРезультат оператора '=' (строгое совпадение):")
    print_table(exact)
    print("\nРезультат оператора LIKE (подстрочный поиск):")
    print_table(like_)
    print("\nВывод: '=' подходит для точного совпадения. 'LIKE' находит частичные совпадения,\nнапример, включает варианты с добавочными словами или переводами в названии.")


def action_delete_before_2005_and_vacuum() -> None:
    with DatabaseManager(DB_PATH) as db:
        deleted = db.delete_records(
            table_name="imdb_movies",
            where_clause="year < ?",
            params=(2005,),
        )
        print(f"Удалено записей: {deleted}")
        # VACUUM после commit
        db.vacuum()
        print("Выполнен VACUUM (оптимизация файла БД)")


def action_add_movie() -> None:
    print("Введите данные фильма (пустое — пропустить поле):")
    title = input("Название *: ").strip()
    if not title:
        print("Название обязательно")
        return
    def to_int(s: str) -> int | None:
        s = s.strip()
        return int(s) if s.isdigit() else None
    def to_float(s: str) -> float | None:
        try:
            return float(s.strip())
        except Exception:
            return None
    year = to_int(input("Год: "))
    genre = input("Жанр: ").strip() or None
    country = input("Страна: ").strip() or None
    director = input("Режиссёр: ").strip() or None
    rating = to_float(input("Рейтинг (например, 8.6): "))
    votes = to_int(input("Голоса: "))
    link = input("Ссылка: ").strip() or None
    with DatabaseManager(DB_PATH) as db:
        db.create_table_imdb()
        new_id = db.insert_record(
            table_name="imdb_movies",
            data={
                "title": title,
                "year": year,
                "genre": genre,
                "country": country,
                "director": director,
                "rating": rating,
                "votes": votes,
                "link": link,
            },
        )
        print(f"Добавлено, id={new_id}")


def action_count() -> None:
    with DatabaseManager(DB_PATH) as db:
        cnt = db.count_records("imdb_movies")
    print(f"Всего фильмов в базе: {cnt}")

# ---------- Меню ----------

MENU = {
    "1": ("Импортировать CSV в базу", action_import_csv),
    "2": ("Поиск фильмов по жанру", action_search_by_genre),
    "3": ("Поиск фильма по слову в названии (LIKE)", action_search_by_title_word),
    "4": ("Топ-10 фильмов после 2015 года по рейтингу", action_top10_after_2015),
    "5": ("Сравнение '=' и LIKE в запросах", action_compare_equals_vs_like),
    "6": ("Удалить фильмы старше 2005 года + VACUUM", action_delete_before_2005_and_vacuum),
    "7": ("Добавить новый фильм вручную", action_add_movie),
    "8": ("Показать количество фильмов в базе", action_count),
    "0": ("Выход", None),
}


def main() -> None:
    ensure_schema()
    while True:
        print("\n=== Меню ===")
        for k in sorted(MENU.keys(), key=lambda x: int(x) if x.isdigit() else 999):
            print(f"{k}. {MENU[k][0]}")
        choice = input("Выберите действие: ").strip()
        if choice == "0":
            print("Выход…")
            break
        action = MENU.get(choice)
        if not action:
            print("Неверный выбор")
            continue
        try:
            action[1]()  # вызываем функцию
        except Exception as e:
            print("Ошибка:", e)


if __name__ == "__main__":
    main()
