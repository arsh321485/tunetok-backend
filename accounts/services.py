import os
import secrets
from datetime import date

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

EU = {
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czechia", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Ireland",
    "Italy", "Latvia", "Lithuania", "Luxembourg", "Malta", "Netherlands", "Poland",
    "Portugal", "Romania", "Slovakia", "Slovenia", "Spain", "Sweden",
}


def hash_code(code: str) -> str:
    return make_password(code)


def code_matches(code: str, code_hash: str) -> bool:
    return check_password(code, code_hash)


def new_code() -> str:
    return f"{secrets.randbelow(1000000):06d}"


def send_email(to_email: str, subject: str, body: str) -> bool:
    key = settings.SENDGRID_API_KEY
    sender = settings.SENDGRID_FROM_EMAIL
    if not key or not sender:
        return False
    message = Mail(from_email=sender, to_emails=to_email, subject=subject, plain_text_content=body)
    SendGridAPIClient(key).send(message)
    return True


def send_login_code(email: str, code: str) -> bool:
    return send_email(
        email,
        "Your TuneTok code",
        f"Your TuneTok sign-in code is {code}. It expires in 10 minutes. "
        "If you did not ask for this, you can ignore the email.",
    )


def add_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def age_on(dob: date, today: date | None = None) -> int:
    today = today or date.today()
    years = today.year - dob.year
    if (today.month, today.day) < (dob.month, dob.day):
        years -= 1
    return years


def consent_required(country: str, years: int) -> bool:
    if country == "India":
        return years < 18
    if country in EU or country == "United Kingdom":
        return years < 16
    return False


def adult_age(country: str) -> int:
    if country == "India":
        return 18
    if country in EU or country == "United Kingdom":
        return 16
    return 13
