from decimal import Decimal
from urllib.parse import quote, urlsplit
from uuid import uuid4
import logging

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils import timezone
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)


def stripe_failure(endpoint, reason, http_status=None):
    """Сообщить этап ошибки без ключей, заголовков и тела ответа Stripe."""
    logger.warning("Stripe: endpoint=%s reason=%s http_status=%s", endpoint, reason, http_status)
    messages = {
        "timeout": "Stripe не ответил за отведённое время.",
        "tls": "Не удалось проверить SSL-сертификат Stripe.",
        "connection": "Не удалось подключиться к Stripe. Проверьте сеть и прокси.",
        "credentials": "Stripe отклонил API-ключ или его права доступа.",
        "parameters": "Stripe отклонил параметры запроса. Подробности доступны в журнале запросов Stripe.",
        "rate_limit": "Превышен лимит запросов к Stripe.",
        "response": "Stripe вернул некорректный ответ.",
        "request": "Ошибка запроса к Stripe.",
    }
    raise StripeUnavailable(f"{messages[reason]} Этап: {endpoint}.", code=f"stripe_{reason}")


class StripeUnavailable(APIException):
    status_code = 502
    default_detail = "Не удалось создать ссылку на оплату. Попробуйте позже."
    default_code = "stripe_unavailable"


class StripeNotConfigured(APIException):
    status_code = 503
    default_detail = "Тестовая оплата Stripe не настроена."
    default_code = "stripe_not_configured"


def check_stripe_settings(require_redirects=True):
    """Проверить настройки до первого обращения к платёжному сервису."""
    if not settings.STRIPE_SECRET_KEY.startswith(("sk_test_", "rk_test_")):
        raise StripeNotConfigured()
    if not require_redirects:
        return
    try:
        for url in (settings.STRIPE_SUCCESS_URL, settings.STRIPE_CANCEL_URL):
            URLValidator(schemes=["http", "https"])(url)
    except ValidationError:
        raise StripeNotConfigured()


def stripe_request(method, endpoint, **kwargs):
    """Выполнить запрос к Stripe с общей безопасной обработкой ошибок."""
    try:
        send = requests.post if method == "POST" else requests.get
        response = send(
            f"https://api.stripe.com/v1/{endpoint}",
            auth=(settings.STRIPE_SECRET_KEY, ""),
            timeout=(5, 20),
            **kwargs,
        )
        response.raise_for_status()
        result = response.json()
    except requests.Timeout:
        stripe_failure(endpoint, "timeout")
    except requests.exceptions.SSLError:
        stripe_failure(endpoint, "tls")
    except requests.ConnectionError:
        stripe_failure(endpoint, "connection")
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else None
        if not isinstance(status_code, int):
            status_code = None
        reason = {401: "credentials", 403: "credentials", 400: "parameters", 429: "rate_limit"}.get(status_code, "request")
        stripe_failure(endpoint, reason, status_code)
    except requests.RequestException:
        stripe_failure(endpoint, "request")
    except ValueError:
        stripe_failure(endpoint, "response")
    if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
        stripe_failure(endpoint, "response")
    return result


def stripe_post(endpoint, data, idempotency_key):
    """Отправить форму в Stripe и вернуть JSON."""
    return stripe_request("POST", endpoint, data=data, headers={"Idempotency-Key": idempotency_key})


def session_status_fields(session):
    """Проверить значения Stripe и подготовить поля для сохранения."""
    if session.get("payment_status") not in ("unpaid", "paid", "no_payment_required"):
        stripe_failure("checkout/sessions", "response")
    if session.get("status") not in ("open", "complete", "expired"):
        stripe_failure("checkout/sessions", "response")
    return {
        "payment_status": session["payment_status"],
        "session_status": session["status"],
        "status_checked_at": timezone.now(),
    }


def retrieve_payment_status(payment):
    """Получить и проверить статус сохранённой сессии данного платежа."""
    check_stripe_settings(require_redirects=False)
    endpoint = f"checkout/sessions/{quote(payment.stripe_session_id, safe='')}"
    session = stripe_request("GET", endpoint)
    if session["id"] != payment.stripe_session_id or session.get("client_reference_id") != str(payment.pk):
        stripe_failure("checkout/sessions", "response")
    return session_status_fields(session)


def create_stripe_product(course, key):
    """Создать продукт с названием курса."""
    return stripe_post("products", {"name": course.title, "metadata[course_id]": course.pk}, key)


def create_stripe_price(product_id, amount, key):
    """Создать разовую цену в центах, сохраняя точность Decimal."""
    return stripe_post("prices", {
        "product": product_id, "currency": "usd", "unit_amount": int(amount * Decimal("100")),
    }, key)


def create_stripe_session(price_id, payment, key):
    """Получить Checkout-сессию с ценой именно созданного продукта."""
    result = stripe_post("checkout/sessions", {
        "mode": "payment", "allowed_payment_method_types[0]": "card",
        "line_items[0][price]": price_id, "line_items[0][quantity]": 1,
        "success_url": settings.STRIPE_SUCCESS_URL, "cancel_url": settings.STRIPE_CANCEL_URL,
        "client_reference_id": str(payment.pk), "metadata[payment_id]": payment.pk,
    }, key)
    url = result.get("url")
    try:
        URLValidator(schemes=["https"])(url)
        if urlsplit(url).hostname != "checkout.stripe.com":
            raise ValueError
    except (ValidationError, ValueError, TypeError):
        stripe_failure("checkout/sessions", "response")
    return result


def create_course_checkout(payment):
    """Создать продукт, цену и сессию; вернуть данные для локального платежа."""
    check_stripe_settings()
    key = uuid4().hex
    product = create_stripe_product(payment.course, f"{key}-product")
    price = create_stripe_price(product["id"], payment.amount, f"{key}-price")
    session = create_stripe_session(price["id"], payment, f"{key}-session")
    return {
        "stripe_product_id": product["id"], "stripe_price_id": price["id"],
        "stripe_session_id": session["id"], "payment_url": session["url"],
        **session_status_fields(session),
    }
