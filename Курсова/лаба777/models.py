"""Моделі предметної області: клієнт, тури, бронювання, ітератори, функтор."""
import logging
import re
import time
from collections import deque
from copy import copy
from dataclasses import dataclass
from datetime import date
from enum import Enum

logger = logging.getLogger("tour_agency")  # повідомлення про хід бронювання

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^\+?\d{7,15}$")


def days_label(count):
    """Кількість днів із правильною відмінковою формою: 1 день, 2 дні, 5 днів."""
    if count % 10 == 1 and count % 100 != 11:
        word = "день"
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = "дні"
    else:
        word = "днів"
    return f"{count} {word}"


class TourType(Enum):
    """Тип туру."""
    BEACH = "Пляжний"
    EXCURSION = "Екскурсійний"
    ADVENTURE = "Пригодницький"


class BookingStatus(Enum):
    """Статус бронювання."""
    PENDING = "Очікує"
    CONFIRMED = "Підтверджено"
    CANCELED = "Скасовано"
    EXPIRED = "Прострочено"


ACTIVE_BOOKING_STATUSES = (BookingStatus.PENDING, BookingStatus.CONFIRMED)


@dataclass
class Customer:
    """Клієнт агентства (dataclass); дані перевіряються під час створення."""
    name: str
    email: str
    phone: str

    def __post_init__(self):
        """Обрізає пробіли та перевіряє ім'я, email і телефон (ValueError)."""
        self.name, self.email, self.phone = (
            value.strip() for value in (self.name, self.email, self.phone))
        if not self.name:
            raise ValueError("Ім'я клієнта не може бути порожнім.")
        if not EMAIL_PATTERN.match(self.email):
            raise ValueError("Email має бути у форматі name@domain.com.")
        if not PHONE_PATTERN.match(self.phone):
            raise ValueError("Телефон має містити від 7 до 15 цифр "
                             "(можна з + на початку).")


class Tour:
    """Базовий тур. Підкласи перевизначають calculate_final_price()."""

    _tour_id = None  # значення за замовчуванням для об'єктів зі старого pickle
    # Поля, які дозволено змінювати через TourManager.edit_tour()
    EDITABLE_FIELDS = ("title", "price", "duration", "direction",
                       "start_date", "seats", "service_fee")
    # Імена атрибутів зі старих резервних копій (були публічними, стали властивостями)
    _LEGACY_FIELDS = ("seats", "direction", "excursions", "difficulty", "all_inclusive")

    def __init__(self, title, price, duration, tour_type, direction, start_date,
                 seats=10, service_fee=0, tour_id=None):
        self._title = ""
        self._price = 0
        self._duration = 1
        self._start_date = None
        self._service_fee = 0
        self._reserved = 0
        self.tour_type = tour_type
        self.tour_id = tour_id

        self.title = title
        self.price = price
        self.duration = duration
        self.direction = direction
        self.start_date = start_date
        self.seats = seats
        self.service_fee = service_fee

    def __setstate__(self, state):
        """Відновлення зі старого pickle: seats -> _seats тощо."""
        state = dict(state)
        for name in self._LEGACY_FIELDS:
            if name in state:
                state["_" + name] = state.pop(name)
        if isinstance(state.get("_direction"), str):
            state["_direction"] = state["_direction"].strip()
        self.__dict__.update(state)

    @property
    def direction(self):
        return self._direction

    @direction.setter
    def direction(self, value):
        if not value.strip():
            raise ValueError("Напрямок туру не може бути порожнім.")
        self._direction = value.strip()

    @property
    def seats(self):
        return self._seats

    @seats.setter
    def seats(self, value):
        if value < 1:
            raise ValueError("Кількість місць має бути не менше 1.")
        if value < self._reserved:
            raise ValueError(f"Кількість місць не може бути меншою за кількість "
                             f"заброньованих ({self._reserved}).")
        self._seats = value

    @property
    def tour_id(self):
        """Унікальний ідентифікатор туру (напр. T001); призначається один раз."""
        return self._tour_id

    @tour_id.setter
    def tour_id(self, value):
        if value is not None:
            value = str(value).strip().upper()
            if not value:
                raise ValueError("ID туру не може бути порожнім.")
        if self._tour_id is not None and value != self._tour_id:
            raise ValueError("ID туру не можна змінювати.")
        self._tour_id = value

    @property
    def title(self):
        return self._title

    @title.setter
    def title(self, value):
        if len(value.strip()) < 3:
            raise ValueError("Назва туру має містити мінімум 3 символи.")
        self._title = value

    @property
    def price(self):
        return self._price

    @price.setter
    def price(self, value):
        if value < 0:
            raise ValueError("Ціна туру не може бути від'ємною.")
        self._price = value

    @property
    def duration(self):
        return self._duration

    @duration.setter
    def duration(self, value):
        if value <= 0:
            raise ValueError("Тривалість має бути більше 0 днів.")
        self._duration = value

    @property
    def start_date(self):
        return self._start_date

    @start_date.setter
    def start_date(self, value):
        if value < date.today():
            raise ValueError("Дата початку туру не може бути в минулому.")
        self._start_date = value

    @property
    def service_fee(self):
        return self._service_fee

    @service_fee.setter
    def service_fee(self, value):
        if value < 0:
            raise ValueError("Сервісний збір не може бути від'ємним.")
        self._service_fee = value

    @property
    def reserved(self):
        """Кількість зарезервованих місць."""
        return self._reserved

    @property
    def free_seats(self):
        """Кількість вільних місць."""
        return self.seats - self._reserved

    @property
    def is_available(self):
        """Тур ще не почався і має вільні місця."""
        return self.start_date > date.today() and self.free_seats > 0

    @property
    def total_price(self):
        """Ціна до сплати: ціна за типом туру плюс сервісний збір."""
        return round(self.calculate_final_price() + self.service_fee, 2)

    def calculate_final_price(self):
        """Ціна з урахуванням типу туру (перевизначається в нащадках)."""
        return self.price

    @staticmethod
    def _rate_by_days(days_before, rules, default):
        """Перше правило (мін. днів, частка штрафу), що підходить; інакше default."""
        for min_days, rate in rules:
            if days_before >= min_days:
                return rate
        return default

    def cancellation_fee_rate(self, days_before_start):
        """Частка вартості, яку агентство утримує при скасуванні (0..1)."""
        return self._rate_by_days(days_before_start, ((14, 0.1), (7, 0.3)), 0.6)

    def cancellation_fee(self, days_before_start):
        """Штраф за скасування, грн (поліморфно залежить від типу туру)."""
        if days_before_start < 0:
            raise ValueError("Кількість днів до початку не може бути від'ємною.")
        return round(self.total_price * self.cancellation_fee_rate(days_before_start), 2)

    def reserve(self):
        """Резервує одне місце; ValueError, якщо вільних місць немає."""
        if self.free_seats <= 0:
            raise ValueError("Вільних місць на цей тур немає.")
        self._reserved += 1

    def release(self):
        """Звільняє одне зарезервоване місце."""
        if self._reserved > 0:
            self._reserved -= 1

    def _specific_repr(self):
        return ""

    def _specific_details(self):
        """Додаткові рядки деталей, специфічні для типу туру (перевизначається)."""
        return []

    def details(self, today=None):
        """Список пар (назва, значення) для детального перегляду туру."""
        today = today or date.today()
        days = max((self.start_date - today).days, 0)
        return [
            ("ID", self.tour_id or "—"),
            ("Назва", self.title),
            ("Тип туру", self.tour_type.value),
            ("Напрямок", self.direction),
            ("Дата початку", f"{self.start_date:%d.%m.%Y}"),
            ("Тривалість", f"{self.duration} дн."),
            ("Місць усього / вільних", f"{self.seats} / {self.free_seats}"),
            *self._specific_details(),
            ("Базова ціна", f"{self.price:.2f} грн"),
            ("Ціна з урахуванням типу туру", f"{self.calculate_final_price():.2f} грн"),
            ("Сервісний збір", f"{self.service_fee:.2f} грн"),
            ("До сплати", f"{self.total_price:.2f} грн"),
            ("Доступний для бронювання", "так" if self.is_available else "ні"),
            (f"Штраф за скасування сьогодні ({days} дн. до початку)",
             f"{self.cancellation_fee(days):.2f} грн"),
        ]

    def __add__(self, other):
        """Tour + Tour — сума цін; Tour + число — копія туру з більшим сервісним збором."""
        if isinstance(other, Tour):
            return round(self.total_price + other.total_price, 2)
        if isinstance(other, (int, float)):
            result = copy(self)
            result._reserved = 0
            result.service_fee = self.service_fee + other
            return result
        return NotImplemented

    # Критерії порівняння турів: ціна до сплати або дата початку.
    COMPARE_KEYS = {
        "price": lambda tour: tour.total_price,
        "date": lambda tour: tour.start_date,
    }

    def compare(self, other, criterion="price"):
        """Порівняння з іншим туром за ціною або датою початку.

        Повертає -1, якщо цей тур «менший» (дешевший / починається раніше),
        1, якщо «більший», і 0, якщо значення однакові.
        """
        if not isinstance(other, Tour):
            raise TypeError("Порівнювати можна лише з об'єктом Tour.")
        if criterion not in self.COMPARE_KEYS:
            raise ValueError("Порівнювати можна лише за ціною (price) "
                             "або датою початку (date).")
        mine, theirs = (self.COMPARE_KEYS[criterion](tour) for tour in (self, other))
        return (mine > theirs) - (mine < theirs)

    # Оператори порівняння працюють за ціною; > і >= Python виводить із < і <=.
    # __eq__ навмисно не перевизначено: різні тури з однаковою ціною — не «той самий» тур.
    def __lt__(self, other):
        """Порівняння за ціною до сплати (оператор <)."""
        if not isinstance(other, Tour):
            return NotImplemented
        return self.compare(other, "price") < 0

    def __le__(self, other):
        """Порівняння за ціною до сплати (оператор <=)."""
        if not isinstance(other, Tour):
            return NotImplemented
        return self.compare(other, "price") <= 0

    def __str__(self):
        """Короткий опис туру для користувача."""
        return (f"[{self.tour_id or '—'}] {self.title} | {self.tour_type.value} | {self.direction} | "
                f"{self.start_date:%d.%m.%Y} | {days_label(self.duration)} | "
                f"базова ціна {self.price:.2f} грн | "
                f"до сплати {self.total_price:.2f} грн")

    def __repr__(self):
        """Рядок для налагодження: клас і ключові поля."""
        return (f"{type(self).__name__}({self.title!r}, {self.price!r}, "
                f"{self.duration!r}, {self._specific_repr()}"
                f"{self.direction!r}, {self.start_date!r})")


class BeachTour(Tour):
    """Пляжний тур: дорожчий, якщо «все включено»."""
    EDITABLE_FIELDS = Tour.EDITABLE_FIELDS + ("all_inclusive",)

    def __init__(self, title, price, duration, all_inclusive, direction, start_date,
                 **options):
        super().__init__(title, price, duration, TourType.BEACH, direction,
                         start_date, **options)
        self.all_inclusive = all_inclusive

    @property
    def all_inclusive(self):
        return self._all_inclusive

    @all_inclusive.setter
    def all_inclusive(self, value):
        if not isinstance(value, bool):
            raise ValueError("«Все включено» має бути так або ні.")
        self._all_inclusive = value

    def calculate_final_price(self):
        """Надбавка 25%, якщо тур «все включено»."""
        return self.price * 1.25 if self.all_inclusive else self.price

    def cancellation_fee_rate(self, days_before_start):
        # авіаквитки та готель майже не повертаються
        """Строгі умови: авіаквитки й готель майже не повертаються."""
        return self._rate_by_days(days_before_start,
                                  ((30, 0.0), (14, 0.25), (7, 0.5)), 1.0)

    def _specific_repr(self):
        return f"{self.all_inclusive!r}, "

    def _specific_details(self):
        return [("Все включено", "так" if self.all_inclusive else "ні")]


class ExcursionTour(Tour):
    """Екскурсійний тур: вартість залежить від кількості екскурсій."""
    EXCURSION_COST = 300
    EDITABLE_FIELDS = Tour.EDITABLE_FIELDS + ("excursions",)

    def __init__(self, title, price, duration, excursions, direction, start_date,
                 **options):
        super().__init__(title, price, duration, TourType.EXCURSION, direction,
                         start_date, **options)
        self.excursions = excursions

    @property
    def excursions(self):
        return self._excursions

    @excursions.setter
    def excursions(self, value):
        if value < 1:
            raise ValueError("Екскурсійний тур має містити хоча б одну екскурсію.")
        self._excursions = value

    def calculate_final_price(self):
        """Базова ціна плюс вартість усіх екскурсій."""
        return self.price + self.excursions * self.EXCURSION_COST

    def cancellation_fee_rate(self, days_before_start):
        # квитки на екскурсії зазвичай можна повернути майже до кінця
        """М'які умови: екскурсії зазвичай можна скасувати майже до кінця."""
        return self._rate_by_days(days_before_start, ((14, 0.0), (7, 0.2)), 0.4)

    def _specific_repr(self):
        return f"{self.excursions!r}, "

    def _specific_details(self):
        return [("Кількість екскурсій", self.excursions),
                ("Вартість екскурсій", f"{self.excursions * self.EXCURSION_COST:.2f} грн")]


class AdventureTour(Tour):
    """Пригодницький тур: вартість залежить від складності (1–5)."""
    EDITABLE_FIELDS = Tour.EDITABLE_FIELDS + ("difficulty",)

    def __init__(self, title, price, duration, difficulty, direction, start_date,
                 **options):
        super().__init__(title, price, duration, TourType.ADVENTURE, direction,
                         start_date, **options)
        self.difficulty = difficulty

    @property
    def difficulty(self):
        return self._difficulty

    @difficulty.setter
    def difficulty(self, value):
        if not 1 <= value <= 5:
            raise ValueError("Складність має бути від 1 до 5.")
        self._difficulty = value

    def calculate_final_price(self):
        """Надбавка 10% за кожен рівень складності."""
        return self.price * (1 + 0.1 * self.difficulty)

    def cancellation_fee_rate(self, days_before_start):
        # гід, спорядження та групове бронювання оплачуються наперед
        """Гід і спорядження оплачуються наперед, тож умови суворі."""
        return self._rate_by_days(days_before_start, ((21, 0.1), (7, 0.4)), 1.0)

    def _specific_repr(self):
        return f"{self.difficulty!r}, "

    def _specific_details(self):
        return [("Складність", f"{self.difficulty} з 5")]


class Booking:
    """Бронювання туру; працює як менеджер контексту (утримання місця)."""

    DEFAULT_TIMEOUT = 60
    _booking_id = None  # значення за замовчуванням для старого pickle
    _cancellation_fee = 0.0

    def __init__(self, customer, tour, timeout=DEFAULT_TIMEOUT):
        self.customer = customer
        self.tour = tour
        self.timeout = timeout
        self.status = BookingStatus.PENDING
        self._started_at = None
        self._holds_seat = False

    @property
    def booking_id(self):
        """Унікальний ідентифікатор бронювання (напр. B001); призначається один раз."""
        return self._booking_id

    @booking_id.setter
    def booking_id(self, value):
        value = str(value).strip().upper()
        if not value:
            raise ValueError("ID бронювання не може бути порожнім.")
        if self._booking_id is not None and value != self._booking_id:
            raise ValueError("ID бронювання не можна змінювати.")
        self._booking_id = value

    @property
    def cancellation_fee(self):
        """Штраф, утриманий при скасуванні, грн."""
        return self._cancellation_fee

    @cancellation_fee.setter
    def cancellation_fee(self, value):
        if value < 0:
            raise ValueError("Штраф не може бути від'ємним.")
        self._cancellation_fee = value

    @property
    def is_active(self):
        """Бронювання очікує або підтверджене."""
        return self.status in ACTIVE_BOOKING_STATUSES

    def cancellation_quote(self, today=None):
        """Розрахунок скасування без виконання: (днів до початку, штраф, повернення)."""
        if not self.is_active:
            raise ValueError("Скасувати можна лише бронювання, що очікує "
                             "або підтверджене.")
        today = today or date.today()
        days = max((self.tour.start_date - today).days, 0)
        fee = self.tour.cancellation_fee(days)
        return days, fee, round(self.tour.total_price - fee, 2)

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value):
        if not isinstance(value, BookingStatus):
            raise ValueError("Некоректний статус бронювання.")
        self._status = value

    def __enter__(self):
        """Резервує місце на турі й запускає відлік часу."""
        if not self.tour.is_available:
            raise ValueError("Тур недоступний для бронювання.")
        self.tour.reserve()
        self._holds_seat = True
        self._started_at = time.monotonic()
        logger.info(f"\n--- Початок бронювання (місце утримується {self.timeout} с) ---")
        return self

    def confirm(self):
        """Підтверджує бронювання, що очікує."""
        if self.status is not BookingStatus.PENDING:
            raise ValueError("Підтвердити можна лише бронювання, що очікує.")
        self.status = BookingStatus.CONFIRMED
        logger.info("Бронювання підтверджено.")

    def cancel(self):
        """Скасовує бронювання й звільняє місце."""
        self.status = BookingStatus.CANCELED
        self._release_seat()
        logger.info("Бронювання скасовано.")

    def _release_seat(self):
        if self._holds_seat:
            self.tour.release()
            self._holds_seat = False

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Завершує бронювання: відкат при помилці, перевірка тайм-ауту."""
        elapsed = time.monotonic() - self._started_at
        if exc_type is not None:
            logger.warning(f'Помилка під час бронювання: {str(exc_val).rstrip(".")}. Місце звільнено.')
            self.status = BookingStatus.CANCELED
            self._release_seat()
        elif elapsed > self.timeout:
            logger.warning(f"Час вичерпано: {elapsed:.1f} с > {self.timeout} с. Місце звільнено.")
            self.status = BookingStatus.EXPIRED
            self._release_seat()
        elif self.status is BookingStatus.PENDING:
            self.status = BookingStatus.CANCELED
            self._release_seat()
        logger.info(f"Фінальний статус: {self.status.value}")
        logger.info("--- Завершення бронювання ---")
        return False

    def __str__(self):
        """Короткий опис бронювання для користувача."""
        text = (f"[{self.booking_id or '—'}] {self.customer.name} | "
                f"{self.tour.title} | {self.status.value}")
        if self.cancellation_fee:
            text += f" | штраф {self.cancellation_fee:.2f} грн"
        return text

    def __repr__(self):
        """Рядок для налагодження."""
        return (f"Booking({self.booking_id!r}, customer={self.customer!r}, "
                f"tour={self.tour.title!r}, "
                f"status={self.status.name})")


class AvailableTourIterator:
    """Власний ітератор: тури, доступні для бронювання, від найдешевших."""
    def __init__(self, tours):
        self._queue = sorted((tour for tour in tours if tour.is_available),
                             key=lambda tour: tour.total_price)
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self):
        """Наступний доступний тур; StopIteration наприкінці."""
        if self._index >= len(self._queue):
            raise StopIteration
        tour = self._queue[self._index]
        self._index += 1
        return tour


class PriceQuoter:
    """Функтор: рахує вартість туру для групи і пам'ятає історію розрахунків."""

    HISTORY_SIZE = 5

    def __init__(self, group_size=4, group_discount=0.1):
        self.configure(group_size, group_discount)
        self.calls_count = 0
        self.total_quoted = 0.0
        self.history = deque(maxlen=self.HISTORY_SIZE)

    def configure(self, group_size, group_discount):
        """Задає розмір групи й знижку (ValueError при некоректних значеннях)."""
        if group_size < 2:
            raise ValueError("Групова знижка діє від 2 осіб.")
        if not 0 <= group_discount < 1:
            raise ValueError("Знижка має бути в межах від 0 до 1.")
        self.group_size = group_size
        self.group_discount = group_discount

    def __call__(self, tour, guests=1):
        """Рахує вартість туру для guests осіб і додає розрахунок в історію."""
        if guests < 1:
            raise ValueError("Кількість осіб має бути не менше 1.")
        if not tour.is_available:
            raise ValueError("Тур недоступний для бронювання.")
        if guests > tour.free_seats:
            raise ValueError(f"Вільних місць лише {tour.free_seats}.")

        discount = self.group_discount if guests >= self.group_size else 0
        quote = round(tour.total_price * guests * (1 - discount), 2)

        self.calls_count += 1
        self.total_quoted += quote
        self.history.append((tour.title, guests, quote))
        return quote


class ConfirmedBookingIterator:
    """Власний ітератор: лише підтверджені бронювання."""
    def __init__(self, bookings):
        self._bookings = bookings
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self):
        """Наступне підтверджене бронювання; StopIteration наприкінці."""
        while self._index < len(self._bookings):
            booking = self._bookings[self._index]
            self._index += 1
            if booking.status is BookingStatus.CONFIRMED:
                return booking
        raise StopIteration


class TourEditTransaction:
    """Менеджер контексту: знімок стану туру перед редагуванням.

    Якщо всередині with виникає помилка, тур повертається до початкового
    стану (відкат), а виняток передається далі.
    """

    def __init__(self, tour):
        self.tour = tour
        self.rolled_back = False
        self._snapshot = None

    def __enter__(self):
        """Робить знімок стану туру."""
        self._snapshot = dict(self.tour.__dict__)
        self.rolled_back = False
        return self.tour

    def __exit__(self, exc_type, exc_val, exc_tb):
        """При помилці повертає тур до знімка; виняток не поглинає."""
        if exc_type is not None:
            self.tour.__dict__.clear()
            self.tour.__dict__.update(self._snapshot)
            self.rolled_back = True
        return False