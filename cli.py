"""Консольний інтерфейс системи управління турагентством."""
import logging
import math
import sys
import time
from datetime import date, datetime

from manager import CONFIG_FILE, TourManager
from models import AdventureTour, BeachTour, Booking, Customer, ExcursionTour, Tour
from samples import create_sample_tours, days_from_now
from storage import read_table

MAX_NUMBER = 1_000_000_000

def read_number(prompt, convert, error):
    """Читає число через convert; ValueError з повідомленням error при некоректному вводі."""
    try:
        value = convert(input(prompt))
    except ValueError:
        raise ValueError(error)
    if not -MAX_NUMBER <= value <= MAX_NUMBER or math.isnan(value):
        raise ValueError(f"Число має бути в межах ±{MAX_NUMBER}.")
    return value


def read_int(prompt):
    """Читає ціле число."""
    return read_number(prompt, int, "Введіть ціле число.")


def read_float(prompt):
    """Читає дійсне число."""
    return read_number(prompt, float, "Введіть число.")


def read_date(prompt):
    """Читає дату у форматі ДД.ММ.РРРР."""
    try:
        return datetime.strptime(input(prompt).strip(), "%d.%m.%Y").date()
    except ValueError:
        raise ValueError("Введіть дату у форматі ДД.ММ.РРРР.")


def read_yes_no(prompt):
    """Читає відповідь «так» або «ні»; повертає True для «так»."""
    answer = input(f"{prompt} (так/ні): ").strip().lower()
    if answer not in ("так", "ні"):
        raise ValueError("Відповідь має бути «так» або «ні».")
    return answer == "так"


def read_tour(manager, prompt="\nНомер або ID туру: "):
    """Приймає порядковий номер зі списку (1, 2, ...) або ID (T001)."""
    raw = input(prompt).strip()
    if raw.isdigit():
        return manager.tour_at(int(raw))
    return manager[raw]


def show_tours(manager):
    """Виводить нумерований список усіх турів."""
    print("\n--- Усі тури ---")
    for number, tour in enumerate(manager.tours, start=1):
        print(f"{number}. {tour} | вільних місць: {tour.free_seats}")


def show_bookings(manager):
    """Виводить нумерований список бронювань."""
    print("\n--- Бронювання ---")
    if not manager.bookings:
        print("Бронювань ще немає.")
    for number, booking in enumerate(manager.bookings, start=1):
        print(f"{number}. {booking}")


def choose_tour(manager):
    """Показує тури та просить вибрати один (номер або ID)."""
    show_tours(manager)
    return read_tour(manager)


def read_customer():
    """Запитує дані клієнта й створює Customer (з валідацією)."""
    name = input("Ім'я клієнта: ")
    email = input("Email: ")
    phone = input("Телефон: ")
    return Customer(name, email, phone)


def read_two_tours(manager):
    """Просить вибрати два тури для порівняння."""
    show_tours(manager)
    first = read_tour(manager, "\nНомер першого туру: ")
    second = read_tour(manager, "Номер другого туру: ")
    return first, second


def create_tour():
    """Запитує дані й створює тур потрібного типу."""
    print("\nТипи турів:")
    print("1 - Пляжний")
    print("2 - Екскурсійний")
    print("3 - Пригодницький")

    choice = input("Оберіть тип туру: ").strip()
    if choice not in ("1", "2", "3"):
        raise ValueError("Некоректний тип туру.")

    title = input("Назва туру: ")
    price = read_float("Ціна: ")
    duration = read_int("Тривалість (днів): ")
    direction = input("Напрямок (країна): ")
    start_date = read_date("Дата початку (ДД.ММ.РРРР): ")
    seats = read_int("Кількість місць: ")

    match choice:
        case "1":
            return BeachTour(title, price, duration, read_yes_no("Все включено?"),
                             direction, start_date, seats=seats)
        case "2":
            return ExcursionTour(title, price, duration, read_int("Кількість екскурсій: "),
                                 direction, start_date, seats=seats)
        case _:
            return AdventureTour(title, price, duration, read_int("Складність (1-5): "),
                                 direction, start_date, seats=seats)


def show_objects_action(manager):
    """Усі тури та бронювання."""
    show_tours(manager)
    show_bookings(manager)


def book_tour_action(manager):
    """Бронювання туру через менеджер контексту Booking."""
    tour = choose_tour(manager)
    customer = read_customer()

    with Booking(customer, tour, manager.config["booking_timeout"]) as booking:
        if read_yes_no("Підтвердити бронювання?"):
            booking.confirm()
        else:
            booking.cancel()

    manager.add_booking(booking)


def search_action(manager):
    """Пошук туру за назвою чи типом."""
    found = manager.find(input("Назва або тип туру: "))

    if not found:
        print("Нічого не знайдено.")
    for tour in found:
        print(tour)


def add_tour_action(manager):
    """Додає новий тур."""
    tour = create_tour()
    manager.add_tour(tour)
    print("\nТур створено і додано до списку:", tour)


def polymorphism_action():
    """Вартість і штраф скасування для різних типів турів."""
    price = read_float("Базова ціна (грн): ")
    start = days_from_now(30)
    samples = [
        BeachTour("Приклад пляжного", price, 5, True, "Туреччина", start),
        ExcursionTour("Приклад екскурсійного", price, 5, 2, "Італія", start),
        AdventureTour("Приклад пригодницького", price, 5, 4, "Україна", start),
    ]

    print(f"\nБазова ціна однакова: {price:.2f} грн. Метод calculate_final_price():")
    for tour in samples:
        print(f"{tour.tour_type.value}: {tour.calculate_final_price():.2f} грн")
    print("(пляжний — все включено, екскурсійний — 2 екскурсії, пригодницький — складність 4)")

    days = read_int("\nЗа скільки днів до початку скасування? ")
    print(f"\nШтраф за скасування за {days} дн. до початку (cancellation_fee()):")
    for tour in samples:
        print(f"{tour.tour_type.value}: {tour.cancellation_fee(days):.2f} грн "
              f"({tour.cancellation_fee_rate(days):.0%} від вартості)")


def architecture_action(manager):
    """Демонстрація наслідування та композиції."""
    print("\n--- Наслідування (IS-A) ---")
    for cls in (BeachTour, ExcursionTour, AdventureTour):
        print(f"{cls.__name__} наслідує {cls.__bases__[0].__name__}: {issubclass(cls, Tour)}")

    print("\n--- Композиція (HAS-A) ---")
    print(f"TourManager містить список із {len(manager)} об'єктів Tour:")
    for tour in manager.tours:
        print(f"- {tour.title}: клас {type(tour).__name__}, "
              f"є Tour: {isinstance(tour, Tour)}")


def available_tours_action(manager):
    """Власний ітератор — доступні тури від найдешевших."""
    print("\n--- Доступні для бронювання (від найдешевших) ---")
    shown = 0
    for shown, tour in enumerate(manager, start=1):
        print(f"{shown}. {tour} | вільних місць: {tour.free_seats}")
    if not shown:
        print("Доступних турів немає.")


def filter_action(manager):
    """Фільтрація турів генераторами."""
    print("\n1 - За напрямком")
    print("2 - За бюджетом")
    print("3 - За періодом")

    match input("Оберіть фільтр: ").strip():
        case "1":
            tours = manager.by_direction(input("Напрямок: "))
        case "2":
            tours = manager.within_budget(read_float("Максимальна ціна (грн): "))
        case "3":
            start = read_date("Початок періоду (ДД.ММ.РРРР): ")
            tours = manager.in_period(start, read_date("Кінець періоду (ДД.ММ.РРРР): "))
        case _:
            raise ValueError("Некоректний фільтр.")

    shown = 0
    for shown, tour in enumerate(tours, start=1):
        print(f"{shown}. {tour}")
    if not shown:
        print("Нічого не знайдено.")


def verdict(first, second, result, phrase):
    """Підпис результату Tour.compare(): -1 — перший, 1 — другий, 0 — однаково."""
    if result == 0:
        return "однаково"
    return f"{phrase} — {(first if result < 0 else second).title}"


def compare_action(manager):
    """Порівняння двох турів за ціною та датою."""
    first, second = read_two_tours(manager)

    print(f"\nЦіна: {first.total_price:.2f} грн проти {second.total_price:.2f} грн")
    print(f"first < second: {first < second}")
    print(f"first > second: {first > second}")
    print(f"first <= second: {first <= second}")

    print(f"\nЗа ціною: {verdict(first, second, first.compare(second, 'price'), 'дешевший')}")
    print(f"За датою: {verdict(first, second, first.compare(second, 'date'), 'починається раніше')}"
          f" ({first.start_date:%d.%m.%Y} і {second.start_date:%d.%m.%Y})")

    for criterion, label in (("price", "ціною"), ("date", "датою початку")):
        print(f"\nТури за {label}:")
        for tour in manager.sorted_by(criterion):
            print(f"- {tour.title}: {tour.total_price:.2f} грн, {tour.start_date:%d.%m.%Y}")


def add_action(manager):
    """Оператор + для турів."""
    first, second = read_two_tours(manager)
    fee = read_float("Сервісний збір (грн): ")

    print(f"\nTour + Tour: {first.total_price:.2f} + {second.total_price:.2f} = "
          f"{first + second:.2f} грн")

    with_fee = first + fee
    print(f"Tour + число: {with_fee.total_price:.2f} грн "
          f"(збір {with_fee.service_fee:.2f} грн)")
    print(f"Оригінал не змінено: {first.total_price:.2f} грн, "
          f"це той самий об'єкт: {with_fee is first}")

    try:
        first + "збір"
    except TypeError as error:
        print("Помилка:", error)


def str_repr_action(manager):
    """__str__ та __repr__."""
    tour = manager.tour_at(1)
    customer = Customer("Іван Петренко", "ivan@example.com", "+380501234567")
    print("\nprint(tour):")
    print(tour)
    print("\nrepr(tour):")
    print(repr(tour))
    print("\nprint([tour, customer]):")
    print([tour, customer])
    print("\nrepr(manager):")
    print(repr(manager))


def timeout_action(manager):
    """Бронювання з перевищенням тайм-ауту."""
    tour = choose_tour(manager)
    customer = read_customer()

    with Booking(customer, tour, timeout=1) as booking:
        booking.confirm()
        print("Клієнт довго оплачує (пауза 2 с)...")
        time.sleep(2)

    manager.add_booking(booking)
    print(f"Вільних місць після бронювання: {tour.free_seats}")


def failure_action(manager):
    """Збій усередині with (відкат бронювання)."""
    tour = choose_tour(manager)
    customer = read_customer()
    print(f"Вільних місць до бронювання: {tour.free_seats}")

    try:
        with Booking(customer, tour, manager.config["booking_timeout"]) as booking:
            booking.confirm()
            raise RuntimeError("Збій платіжної системи")
    except RuntimeError as error:
        print("Помилку перехоплено ззовні:", error)

    manager.add_booking(booking)
    print(f"Вільних місць після збою: {tour.free_seats}")


def print_table(filename):
    """Виводить CSV-файл як таблицю."""
    for row in read_table(filename):
        print(" | ".join(row))


def statistics_action(manager):
    """CSV-статистика популярності напрямків."""
    filename = manager.config["stats_file"]
    manager.export_statistics(filename)
    print(f"\nСтатистику популярності напрямків збережено у {filename}:")
    print_table(filename)


def quote_action(manager):
    """Розрахунок для групи (функтор)."""
    tour = choose_tour(manager)
    guests = read_int("Кількість осіб: ")
    quoter = manager.quoter
    quote = quoter(tour, guests)

    print(f"\nВартість для {guests} осіб: {quote:.2f} грн")
    print(f"Викликів функтора: {quoter.calls_count}, "
          f"сума всіх розрахунків: {quoter.total_quoted:.2f} грн")
    print(f"Останні розрахунки (до {quoter.HISTORY_SIZE}):")
    for title, count, price in quoter.history:
        print(f"- {title} | {count} осіб | {price:.2f} грн")


def confirmed_bookings_action(manager):
    """Власний ітератор — підтверджені бронювання."""
    print("\n--- Підтверджені бронювання (власний ітератор) ---")
    shown = 0
    for shown, booking in enumerate(manager.confirmed_bookings(), start=1):
        print(f"{shown}. {booking}")
    if not shown:
        print("Підтверджених бронювань немає. Спершу забронюйте тур (пункт 2).")


def pages_action(manager):
    """Генератор — тури по сторінках."""
    print(f"\n--- Тури по {manager.config['page_size']} на сторінці (генератор) ---")
    for number, page in enumerate(manager.tours_by_pages(), start=1):
        print(f"\nСторінка {number}:")
        for tour in page:
            print(f"- {tour}")


def save_action(manager):
    """Зберігає стан у pickle."""
    filename = manager.config["backup_file"]
    manager.save_state(filename)
    print(f"\nСтан системи збережено у {filename}: {manager!r}")


def load_action(manager):
    """Відновлює стан із pickle."""
    filename = manager.config["backup_file"]
    manager.load_state(filename)
    print(f"\nСтан системи відновлено з {filename}: {manager!r}")


def report_action(manager):
    """CSV-звіт про бронювання."""
    filename = manager.config["report_file"]
    count = manager.export_report(filename)
    print(f"\nЗвіт про бронювання ({count} записів) збережено у {filename}:")
    print_table(filename)


def config_action(manager):
    """Перечитує налаштування з JSON."""
    manager.load_config(CONFIG_FILE)
    print(f"\nНалаштування з {CONFIG_FILE}:")
    for key, value in manager.config.items():
        print(f"- {key}: {value}")


def lookup_action(manager):
    """Пошук туру за ID або індексом (__getitem__)."""
    show_tours(manager)
    key = input("\nID туру (напр. T001) або індекс з 0: ").strip()
    tour = manager[int(key)] if key.lstrip("-").isdigit() else manager[key]
    print(f"\nЗнайдено: {tour}")
    print(f"repr: {tour!r}")


# поле -> (назва для користувача, функція читання значення)
FIELD_INPUTS = {
    "title": ("Назва", lambda: input("Нова назва: ")),
    "price": ("Ціна, грн", lambda: read_float("Нова ціна: ")),
    "duration": ("Тривалість, днів", lambda: read_int("Нова тривалість: ")),
    "direction": ("Напрямок", lambda: input("Новий напрямок: ")),
    "start_date": ("Дата початку", lambda: read_date("Нова дата (ДД.ММ.РРРР): ")),
    "seats": ("Кількість місць", lambda: read_int("Нова кількість місць: ")),
    "service_fee": ("Сервісний збір, грн", lambda: read_float("Новий збір: ")),
    "all_inclusive": ("Все включено", lambda: read_yes_no("Все включено?")),
    "excursions": ("Кількість екскурсій", lambda: read_int("Нова кількість екскурсій: ")),
    "difficulty": ("Складність (1-5)", lambda: read_int("Нова складність: ")),
}


SETTING_INPUTS = {
    "agency_name": ("Назва агентства", lambda: input("Нова назва: ")),
    "page_size": ("Турів на сторінці", lambda: read_int("Нове значення: ")),
    "booking_timeout": ("Тайм-аут бронювання, с", lambda: read_int("Нове значення: ")),
    "group_size": ("Мін. розмір групи для знижки", lambda: read_int("Нове значення: ")),
    "group_discount": ("Групова знижка (0..1, напр. 0.1)",
                       lambda: read_float("Нове значення: ")),
}


def settings_action(manager):
    """Зміна налаштувань із записом у JSON."""
    keys = list(SETTING_INPUTS)
    changes = {}

    while True:
        print("\nНалаштування:")
        for number, key in enumerate(keys, start=1):
            mark = "  <- нове значення" if key in changes else ""
            print(f"{number}. {SETTING_INPUTS[key][0]}: "
                  f"{changes.get(key, manager.config[key])}{mark}")
        choice = input("Номер параметра (Enter — зберегти): ").strip()
        if not choice:
            break
        if not choice.isdigit() or not 1 <= int(choice) <= len(keys):
            raise ValueError("Некоректний номер параметра.")
        key = keys[int(choice) - 1]
        changes[key] = SETTING_INPUTS[key][1]()

    if not changes:
        print("Змін немає.")
        return
    manager.update_config(**changes)
    manager.save_config(CONFIG_FILE)
    print(f"\nНалаштування застосовано й збережено у {CONFIG_FILE}.")


def details_action(manager):
    """Детальна інформація про тур і його бронювання."""
    tour = choose_tour(manager)
    print(f"\n--- Деталі туру {tour.tour_id} ---")
    for label, value in tour.details():
        print(f"{label}: {value}")
    bookings = list(manager.bookings_of(tour))
    print(f"\nБронювань цього туру: {len(bookings)}")
    for booking in bookings:
        print(f"- {booking}")


def sort_action(manager):
    """Сортування турів або бронювань."""
    print("\n1 - Сортувати тури")
    print("2 - Сортувати бронювання")
    match input("Що сортувати: ").strip():
        case "1":
            keys, sorter = manager.SORT_KEYS, manager.sorted_by
        case "2":
            keys, sorter = manager.BOOKING_SORT_KEYS, manager.sorted_bookings
        case _:
            raise ValueError("Некоректний вибір.")

    criteria = list(keys)
    print()
    for number, criterion in enumerate(criteria, start=1):
        print(f"{number} - {keys[criterion][0]}")
    choice = read_int("Критерій: ")
    if not 1 <= choice <= len(criteria):
        raise ValueError("Некоректний номер критерію.")
    descending = read_yes_no("Від більшого до меншого?")

    shown = 0
    for shown, item in enumerate(sorter(criteria[choice - 1], reverse=descending), start=1):
        print(f"{shown}. {item}")
    if not shown:
        print("Записів немає.")


def format_value(value):
    """Значення поля у вигляді, зручному для користувача."""
    if isinstance(value, bool):
        return "так" if value else "ні"
    if isinstance(value, date):
        return f"{value:%d.%m.%Y}"
    return value


def remove_tour_action(manager):
    """Видалення туру."""
    tour = choose_tour(manager)
    print(f"\nБуде видалено: {tour}")
    if not read_yes_no("Видалити тур?"):
        print("Видалення скасовано.")
        return
    manager.remove_tour(tour.tour_id)
    print("Тур видалено.")


def cancel_booking_action(manager):
    """Скасування бронювання зі штрафом."""
    show_bookings(manager)
    booking = manager.get_booking(input("\nID бронювання (напр. B001): "))
    days, fee, refund = booking.cancellation_quote()
    tour = booking.tour
    print(f"\n{booking}")
    print(f"Тип туру: {tour.tour_type.value}, до початку: {days} дн.")
    print(f"Штраф: {fee:.2f} грн ({tour.cancellation_fee_rate(days):.0%}), "
          f"до повернення: {refund:.2f} грн")
    if not read_yes_no("Скасувати бронювання?"):
        print("Скасування відмінено.")
        return
    manager.cancel_booking(booking.booking_id)
    print(f"Місць на турі тепер вільно: {tour.free_seats}")


def edit_tour_action(manager):
    """Редагування туру з відкатом при помилці."""
    tour = choose_tour(manager)
    fields = tour.EDITABLE_FIELDS
    changes = {}

    while True:
        print(f"\nРедагування: {tour}")
        for number, name in enumerate(fields, start=1):
            label = FIELD_INPUTS[name][0]
            shown = format_value(changes.get(name, getattr(tour, name)))
            mark = "  <- нове значення" if name in changes else ""
            print(f"{number}. {label}: {shown}{mark}")
        choice = input("Номер поля (Enter — застосувати зміни): ").strip()
        if not choice:
            break
        if not choice.isdigit() or not 1 <= int(choice) <= len(fields):
            raise ValueError("Некоректний номер поля.")
        name = fields[int(choice) - 1]
        changes[name] = FIELD_INPUTS[name][1]()

    if not changes:
        print("Змін немає.")
        return
    manager.edit_tour(tour.tour_id, **changes)
    print(f"\nТур оновлено: {tour}")


def run_safely(action, manager):
    """Виконує дію меню; помилки введення не завершують програму."""
    try:
        action(manager)
    except ValueError as error:
        print("\nПомилка:", error)
    except (KeyError, IndexError) as error:
        print("\nПомилка:", error.args[0])
    except TypeError as error:
        print("\nПомилка типу даних:", error)
    except OSError as error:
        print("\nПомилка роботи з файлом:", error)


def submenu(manager, title, items):
    """Підменю: працює, доки користувач не введе 0 (назад)."""
    while True:
        print(f"\n--- {title} ---")
        for number, (label, _) in enumerate(items, start=1):
            print(f"{number} - {label}")
        print("0 - Назад")
        choice = input("Ваш вибір: ").strip()
        if choice == "0":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(items):
            print(f"Невідома команда «{choice}». Введіть номер від 0 до {len(items)}.")
            continue
        run_safely(items[int(choice) - 1][1], manager)


def open_submenu(title, items):
    """Дія головного меню, що відкриває підменю."""
    return lambda manager: submenu(manager, title, items)


# Усі дії приймають manager. Підменю лише групують наявні дії.
VIEW_MENU = (
    ("Показати лише бронювання", show_bookings),
    ("Пошук туру за назвою", search_action),
    ("Знайти тур за ID або індексом (__getitem__)", lookup_action),
    ("Детальна інформація про тур", details_action),
    ("Фільтр турів (генератори)", filter_action),
    ("Сортування (тури / бронювання)", sort_action),
    ("Порівняння турів (за ціною та датою)", compare_action),
    ("Доступні тури (ітератор, від найдешевших)", available_tours_action),
    ("Тури по сторінках (генератор)", pages_action),
    ("Підтверджені бронювання (ітератор)", confirmed_bookings_action),
)

FILES_MENU = (
    ("Зберегти стан системи (pickle)", save_action),
    ("Відновити стан системи (pickle)", load_action),
    ("CSV-звіт про бронювання", report_action),
    ("Змінити налаштування (з записом у JSON)", settings_action),
    ("Перечитати налаштування (JSON)", config_action),
)

DEMO_MENU = (
    ("Поліморфізм (вартість і штраф для різних турів)", lambda manager: polymorphism_action()),
    ("Наслідування і композиція", architecture_action),
    ("Додавання (__add__)", add_action),
    ("__str__ та __repr__", str_repr_action),
    ("Time-Out бронювання", timeout_action),
    ("Збій усередині with (відкат)", failure_action),
    ("Розрахунок для групи (функтор)", quote_action),
)

MAIN_MENU = (
    ("Показати всі тури та бронювання", show_objects_action),
    ("Забронювати тур", book_tour_action),
    ("Скасувати бронювання (штраф залежить від типу туру)", cancel_booking_action),
    ("Додати новий тур", add_tour_action),
    ("Редагувати тур (з відкатом при помилці)", edit_tour_action),
    ("Видалити тур", remove_tour_action),
    ("Перегляд, пошук і сортування >>",
     open_submenu("ПЕРЕГЛЯД, ПОШУК І СОРТУВАННЯ", VIEW_MENU)),
    ("CSV-статистика популярності напрямків", statistics_action),
    ("Файли та налаштування >>",
     open_submenu("ФАЙЛИ ТА НАЛАШТУВАННЯ", FILES_MENU)),
    ("Демонстрація механізмів Python >>",
     open_submenu("ДЕМОНСТРАЦІЯ МЕХАНІЗМІВ PYTHON", DEMO_MENU)),
)


def print_menu(manager):
    """Виводить головне меню."""
    line = "=" * 52
    print(f"\n{line}")
    print(f" {manager.config['agency_name']}")
    print(line)
    for number, (label, _) in enumerate(MAIN_MENU, start=1):
        print(f"{number} - {label}")
    print("0 - Вихід (з автозбереженням)")
    print(line)


def dispatch(manager, command):
    """Виконує команду головного меню; повертає False, коли треба завершити роботу."""
    if command in ("0", "exit"):
        run_safely(save_action, manager)
        print("До побачення!")
        return False
    if command.isdigit() and 1 <= int(command) <= len(MAIN_MENU):
        run_safely(MAIN_MENU[int(command) - 1][1], manager)
    else:
        print(f"Невідома команда «{command}». "
              f"Введіть номер пункту меню від 0 до {len(MAIN_MENU)}.")
    return True


def start_manager():
    """Створює менеджер: налаштування з JSON, стан із pickle або демо-тури."""
    manager = TourManager()
    try:
        manager.load_config(CONFIG_FILE)
        print(f"Налаштування завантажено з {CONFIG_FILE}.")
    except (ValueError, OSError) as error:
        print(f"Помилка: {error} Використано налаштування за замовчуванням.")

    try:
        manager.load_state(manager.config["backup_file"])
        print(f"Стан відновлено з резервної копії: {manager!r}")
    except (ValueError, OSError) as error:
        print(f"{error} Завантажено демонстраційні тури.")
        for tour in create_sample_tours():
            manager.add_tour(tour)
    return manager


def main():
    """Головний цикл меню."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    manager = start_manager()
    running = True

    while running:
        print_menu(manager)
        try:
            running = dispatch(manager, input("Ваш вибір: ").strip().lower())
        except (KeyboardInterrupt, EOFError):
            print("\nРоботу перервано користувачем.")
            running = dispatch(manager, "0")


if __name__ == "__main__":
    main()