"""TourManager: колекції турів і бронювань (композиція), звіти, налаштування."""
import storage
from models import (AvailableTourIterator, BookingStatus, ConfirmedBookingIterator,
                    PriceQuoter, Tour, TourEditTransaction)

CONFIG_FILE = "config.json"
STATS_HEADER = ("Напрямок", "Запитів", "Підтверджено", "Дохід, грн")
REPORT_HEADER = ("№", "Клієнт", "Email", "Телефон", "Тур", "Тип туру",
                 "Напрямок", "Статус", "Вартість, грн", "Штраф за скасування, грн")
DEFAULT_CONFIG = {
    "agency_name": "СИСТЕМА ТУРИСТИЧНОГО АГЕНТСТВА",
    "page_size": 3,
    "booking_timeout": 60,
    "group_size": 4,
    "group_discount": 0.1,
    "backup_file": "agency_state.pkl",
    "report_file": "bookings_report.csv",
    "stats_file": "tour_statistics.csv",
}


class TourManager:
    """Керує колекцією турів і бронювань (композиція)."""

    # критерій -> (назва для користувача, ключ сортування)
    SORT_KEYS = {
        "price": ("Ціна", lambda tour: tour.total_price),
        "date": ("Дата початку", lambda tour: tour.start_date),
        "duration": ("Тривалість", lambda tour: tour.duration),
        "title": ("Назва", lambda tour: tour.title.lower()),
        "direction": ("Напрямок", lambda tour: tour.direction.lower()),
        "type": ("Тип туру", lambda tour: tour.tour_type.value),
        "seats": ("Вільні місця", lambda tour: tour.free_seats),
    }
    BOOKING_SORT_KEYS = {
        "id": ("ID бронювання", lambda booking: booking.booking_id or ""),
        "client": ("Клієнт", lambda booking: booking.customer.name.lower()),
        "tour": ("Тур", lambda booking: booking.tour.title.lower()),
        "status": ("Статус", lambda booking: booking.status.value),
        "price": ("Вартість", lambda booking: booking.tour.total_price),
    }

    def __init__(self):
        """Порожній менеджер зі стандартними налаштуваннями."""
        self._tours = []
        self._bookings = []
        self.config = dict(DEFAULT_CONFIG)
        self.quoter = PriceQuoter(self.config["group_size"],
                                  self.config["group_discount"])

    @property
    def tours(self):
        """Знімок списку турів (кортеж)."""
        return tuple(self._tours)

    @property
    def bookings(self):
        """Знімок списку бронювань (кортеж)."""
        return tuple(self._bookings)

    TOUR_PREFIX = "T"
    BOOKING_PREFIX = "B"

    @staticmethod
    def _next_id(prefix, existing_ids):
        """Наступний вільний ID виду <prefix>NNN (T001, T002, ...)."""
        numbers = [int(i[len(prefix):]) for i in existing_ids
                   if i and i.startswith(prefix) and i[len(prefix):].isdigit()]
        return f"{prefix}{max(numbers, default=0) + 1:03d}"

    def _assign_missing_ids(self):
        """Видає ID об'єктам без ID (наприклад, зі старої резервної копії)."""
        for tour in self._tours:
            if tour.tour_id is None:
                tour.tour_id = self._next_id(
                    self.TOUR_PREFIX, [t.tour_id for t in self._tours])
        for booking in self._bookings:
            if booking.booking_id is None:
                booking.booking_id = self._next_id(
                    self.BOOKING_PREFIX, [b.booking_id for b in self._bookings])

    def add_tour(self, tour):
        """Додає тур; без ID видає наступний (T001, ...), дублікат ID — ValueError."""
        if not isinstance(tour, Tour):
            raise TypeError("Можна додавати лише об'єкти Tour.")
        if tour.tour_id is None:
            tour.tour_id = self._next_id(
                self.TOUR_PREFIX, [t.tour_id for t in self._tours])
        elif any(t.tour_id == tour.tour_id for t in self._tours):
            raise ValueError(f"Тур з ID {tour.tour_id} уже існує.")
        self._tours.append(tour)

    def add_booking(self, booking):
        """Додає бронювання; без ID видає наступний (B001, ...)."""
        if booking.booking_id is None:
            booking.booking_id = self._next_id(
                self.BOOKING_PREFIX, [b.booking_id for b in self._bookings])
        elif any(b.booking_id == booking.booking_id for b in self._bookings):
            raise ValueError(f"Бронювання з ID {booking.booking_id} уже існує.")
        self._bookings.append(booking)

    def __getitem__(self, key):
        """Тур за ID (str, напр. "T001") або за індексом (int, з 0).

        Кидає KeyError, якщо ID не знайдено, і IndexError для поганого індексу.
        """
        if isinstance(key, bool) or not isinstance(key, (int, str)):
            raise TypeError("Ключ має бути ID (рядок) або індексом (ціле число).")
        if isinstance(key, int):
            try:
                return self._tours[key]
            except IndexError:
                raise IndexError(f"Туру з індексом {key} немає "
                                 f"(усього турів: {len(self._tours)}).") from None
        wanted = key.strip().upper()
        for tour in self._tours:
            if tour.tour_id == wanted:
                return tour
        raise KeyError(f"Тур з ID {key.strip()!r} не знайдено.")

    def edit_tour(self, tour_id, **changes):
        """Змінює поля туру атомарно: усе або нічого.

        Приклад: manager.edit_tour("T001", price=21000, seats=12).
        Якщо будь-яке значення некоректне, усі зміни скасовуються.
        """
        tour = self[tour_id]
        if not changes:
            raise ValueError("Не вказано жодного поля для зміни.")
        unknown = [name for name in changes if name not in tour.EDITABLE_FIELDS]
        if unknown:
            raise ValueError(f"Поле «{unknown[0]}» не можна змінити для туру "
                             f"типу «{tour.tour_type.value}».")
        try:
            with TourEditTransaction(tour):
                for name, value in changes.items():
                    setattr(tour, name, value)
        except ValueError as error:
            raise ValueError(f"{str(error).rstrip('.')}. "
                             "Усі зміни скасовано, тур не змінено.") from error
        return tour

    def remove_tour(self, tour_id):
        """Видаляє тур. Не можна видалити тур з активними бронюваннями."""
        tour = self[tour_id]
        active = [b for b in self._bookings if b.tour is tour and b.is_active]
        if active:
            raise ValueError(f"Тур {tour.tour_id} має активні бронювання "
                             f"({len(active)}). Спершу скасуйте їх.")
        self._tours = [t for t in self._tours if t is not tour]  # за ідентичністю
        return tour

    def cancel_booking(self, booking_id, today=None):
        """Скасовує бронювання, звільняє місце; повертає (днів, штраф, повернення)."""
        booking = self.get_booking(booking_id)
        days, fee, refund = booking.cancellation_quote(today)
        booking.cancel()
        booking.cancellation_fee = fee
        return days, fee, refund

    def get_booking(self, booking_id):
        """Бронювання за ID; KeyError, якщо не знайдено."""
        wanted = booking_id.strip().upper()
        for booking in self._bookings:
            if booking.booking_id == wanted:
                return booking
        raise KeyError(f"Бронювання з ID {booking_id.strip()!r} не знайдено.")

    def __len__(self):
        """Кількість турів."""
        return len(self._tours)

    def __iter__(self):
        """Ітератор по доступних турах (від найдешевших)."""
        return AvailableTourIterator(self._tours)

    def __repr__(self):
        """Рядок для налагодження."""
        return f"TourManager(tours={len(self._tours)}, bookings={len(self._bookings)})"

    def confirmed_bookings(self):
        """Ітератор по підтверджених бронюваннях."""
        return ConfirmedBookingIterator(self._bookings)

    def tours_by_pages(self, page_size=None):
        """Генератор: тури сторінками по page_size штук."""
        if page_size is None:
            page_size = self.config["page_size"]
        if page_size < 1:
            raise ValueError("Розмір сторінки має бути не менше 1.")
        for start in range(0, len(self._tours), page_size):
            yield self._tours[start:start + page_size]

    def tour_at(self, number):
        """Тур за порядковим номером (з 1); ValueError, якщо номер некоректний."""
        if not 1 <= number <= len(self._tours):
            raise ValueError("Туру з таким номером немає.")
        return self._tours[number - 1]

    def find(self, keyword):
        """Тури, у назві чи типі яких є ключове слово."""
        keyword = keyword.strip().lower()
        return [tour for tour in self._tours
                if keyword in tour.title.lower() or keyword in tour.tour_type.value.lower()]

    @staticmethod
    def _sort(items, keys, criterion, reverse):
        if criterion not in keys:
            allowed = ", ".join(f"{name} ({label.lower()})" for name, (label, _) in keys.items())
            raise ValueError(f"Невідомий критерій сортування. Доступні: {allowed}.")
        return sorted(items, key=keys[criterion][1], reverse=reverse)

    def sorted_by(self, criterion, reverse=False):
        """Тури, відсортовані за критерієм (price, date, duration, title, ...)."""
        return self._sort(self._tours, self.SORT_KEYS, criterion, reverse)

    def sorted_bookings(self, criterion, reverse=False):
        """Бронювання, відсортовані за критерієм (id, client, tour, status, price)."""
        return self._sort(self._bookings, self.BOOKING_SORT_KEYS, criterion, reverse)

    def bookings_of(self, tour):
        """Генератор: бронювання вказаного туру."""
        for booking in self._bookings:
            if booking.tour is tour:
                yield booking

    def by_direction(self, direction):
        """Генератор: тури за напрямком (частина назви)."""
        direction = direction.strip().lower()
        for tour in self._tours:
            if direction in tour.direction.lower():
                yield tour

    def within_budget(self, max_price):
        """Генератор: тури, що коштують не більше max_price."""
        for tour in self._tours:
            if tour.total_price <= max_price:
                yield tour

    def in_period(self, start, end):
        """Генератор: тури, що починаються в проміжку start..end."""
        if start > end:
            raise ValueError("Початок періоду пізніше за його кінець.")
        for tour in self._tours:
            if start <= tour.start_date <= end:
                yield tour

    def direction_statistics(self):
        """Популярність напрямків: (напрямок, запитів, підтверджено, дохід)."""
        stats = {tour.direction: [0, 0, 0.0] for tour in self._tours}
        for booking in self._bookings:
            row = stats.setdefault(booking.tour.direction, [0, 0, 0.0])
            row[0] += 1
            if booking.status is BookingStatus.CONFIRMED:
                row[1] += 1
                row[2] += booking.tour.total_price
        rows = [(direction, *values) for direction, values in stats.items()]
        return sorted(rows, key=lambda row: (-row[2], -row[1], row[0]))

    def export_statistics(self, filename):
        """Записує статистику напрямків у CSV; повертає її рядки."""
        rows = self.direction_statistics()
        storage.write_table(filename, STATS_HEADER,
                    [(direction, requests, confirmed, f"{revenue:.2f}")
                     for direction, requests, confirmed, revenue in rows])
        return rows

    def booking_rows(self):
        """Генератор: рядки CSV-звіту про бронювання."""
        for number, booking in enumerate(self._bookings, start=1):
            customer, tour = booking.customer, booking.tour
            yield (number, customer.name, customer.email, customer.phone,
                   tour.title, tour.tour_type.value, tour.direction,
                   booking.status.value, f"{tour.total_price:.2f}",
                   f"{booking.cancellation_fee:.2f}")

    def export_report(self, filename):
        """Записує звіт про бронювання у CSV; повертає кількість рядків."""
        return storage.write_table(filename, REPORT_HEADER, self.booking_rows())

    def save_state(self, filename):
        """Зберігає тури, бронювання й функтор у pickle."""
        storage.save_pickle(filename, {"tours": self._tours,
                                       "bookings": self._bookings,
                                       "quoter": self.quoter})

    def load_state(self, filename):
        """Відновлює стан із pickle; ValueError, якщо файл відсутній чи пошкоджений."""
        state = storage.load_pickle(filename)
        try:
            tours, bookings, quoter = state["tours"], state["bookings"], state["quoter"]
        except (KeyError, TypeError):
            raise ValueError(f"Файл {filename} пошкоджено.") from None
        self._tours, self._bookings, self.quoter = tours, bookings, quoter
        self._assign_missing_ids()
        self.quoter.configure(self.config["group_size"], self.config["group_discount"])

    def load_config(self, filename=CONFIG_FILE):
        """Читає налаштування з JSON і перевіряє їх; ValueError при помилці."""
        loaded = storage.load_json(filename)
        if not isinstance(loaded, dict):
            raise ValueError(f"Файл налаштувань {filename} має містити об'єкт JSON.")

        config = {key: loaded.get(key, default) for key, default in DEFAULT_CONFIG.items()}
        self._check_config(config, filename)

        self.quoter.configure(config["group_size"], config["group_discount"])
        self.config = config

    @staticmethod
    def _check_config(config, source):
        """Перевіряє типи та межі параметрів; ValueError, якщо щось не так."""
        for key, default in DEFAULT_CONFIG.items():
            expected = (int, float) if isinstance(default, float) else type(default)
            if isinstance(config[key], bool) or not isinstance(config[key], expected):
                raise ValueError(f"Параметр {key} у {source} має некоректний тип.")
        if not config["agency_name"].strip():
            raise ValueError(f"agency_name у {source} не може бути порожнім.")
        if config["page_size"] < 1 or config["booking_timeout"] <= 0:
            raise ValueError(f"page_size і booking_timeout у {source} мають бути додатними.")

    def update_config(self, **changes):
        """Змінює налаштування атомарно (усе або нічого); файл не записує."""
        unknown = [key for key in changes if key not in DEFAULT_CONFIG]
        if unknown:
            raise ValueError(f"Невідомий параметр налаштувань: {unknown[0]}.")
        if not changes:
            raise ValueError("Не вказано жодного параметра для зміни.")
        new_config = {**self.config, **changes}
        self._check_config(new_config, "налаштуваннях")
        self.quoter.configure(new_config["group_size"], new_config["group_discount"])
        self.config = new_config

    def save_config(self, filename=CONFIG_FILE):
        """Записує поточні налаштування у JSON."""
        storage.save_json(filename, self.config)
