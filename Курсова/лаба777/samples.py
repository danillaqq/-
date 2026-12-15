"""Допоміжні функції: дати та демонстраційні дані."""
from datetime import date, timedelta

from models import AdventureTour, BeachTour, ExcursionTour


def days_from_now(days):
    """Дата через вказану кількість днів від сьогодні."""
    return date.today() + timedelta(days=days)


def create_sample_tours():
    """Демонстраційні тури для першого запуску."""
    return [
        BeachTour("Відпочинок в Анталії", 20000, 7, True, "Туреччина", days_from_now(20)),
        BeachTour("Хургада економ", 18000, 7, False, "Єгипет", days_from_now(35)),
        ExcursionTour("Древній Рим", 15000, 5, 4, "Італія", days_from_now(50)),
        ExcursionTour("Мальовнича Прага", 12000, 4, 3, "Чехія", days_from_now(65)),
        AdventureTour("Карпатський трекінг", 8000, 4, 3, "Україна", days_from_now(12),
                      seats=1),
        AdventureTour("Сплав по Дністру", 6000, 3, 2, "Україна", days_from_now(28)),
    ]
