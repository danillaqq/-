"""Серіалізація й файловий ввід-вивід: pickle, JSON, CSV."""
import csv
import json
import pickle

CSV_DELIMITER = "\t"
CSV_ENCODING = "utf-16"


class _CompatUnpickler(pickle.Unpickler):
    """Читає й старі резервні копії, де класи ще лежали в модулі tour_system."""

    LEGACY_MODULES = ("tour_system", "__main__")

    def find_class(self, module, name):
        if module in self.LEGACY_MODULES:
            import manager  # імпорт тут, щоб уникнути циклічної залежності
            import models
            for target in (models, manager):
                if hasattr(target, name):
                    return getattr(target, name)
        return super().find_class(module, name)


def save_pickle(filename, data):
    """Записує об'єкт у файл за допомогою pickle."""
    with open(filename, "wb") as file:
        pickle.dump(data, file)


def load_pickle(filename):
    """Читає об'єкт із pickle; ValueError, якщо файл відсутній чи пошкоджений."""
    try:
        with open(filename, "rb") as file:
            return _CompatUnpickler(file).load()
    except FileNotFoundError:
        raise ValueError(f"Файл {filename} не знайдено.") from None
    except (pickle.UnpicklingError, EOFError, AttributeError, ImportError,
            KeyError, TypeError, IndexError):
        raise ValueError(f"Файл {filename} пошкоджено.") from None


def save_json(filename, data):
    """Записує дані у JSON (UTF-8, з відступами)."""
    with open(filename, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)


def load_json(filename):
    """Читає JSON; ValueError, якщо файл відсутній або має некоректний формат."""
    try:
        with open(filename, encoding="utf-8-sig") as file:
            return json.load(file)
    except FileNotFoundError:
        raise ValueError(f"Файл {filename} не знайдено.") from None
    except json.JSONDecodeError:
        raise ValueError(f"Файл {filename} має некоректний формат JSON.") from None


def write_table(filename, header, rows):
    """Записує таблицю у CSV; повертає кількість рядків даних."""
    rows = list(rows)
    with open(filename, "w", newline="", encoding=CSV_ENCODING) as file:
        writer = csv.writer(file, delimiter=CSV_DELIMITER)
        writer.writerow(header)
        writer.writerows(rows)
    return len(rows)


def read_table(filename):
    """Читає CSV-таблицю як список рядків."""
    with open(filename, newline="", encoding=CSV_ENCODING) as file:
        return list(csv.reader(file, delimiter=CSV_DELIMITER))
