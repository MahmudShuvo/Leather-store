import json
import re
from functools import wraps

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F, Prefetch
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import (
    Category,
    DeliveryZone,
    DiscountCode,
    Order,
    OrderItem,
    Product,
    StoreSettings,
    Variant,
    clean_phone,
    size_key,
)

MAX_EACH = 10


def store_data():
    """Everything the storefront shows."""
    variants = Prefetch("variants", Variant.objects.select_related("colour"))
    products, colours = [], {}
    for p in Product.objects.filter(active=True).select_related("category").prefetch_related(variants):
        stock = {}
        for v in p.variants.all():
            colours[v.colour.name] = (v.colour.id, v.colour.hex)
            stock.setdefault(v.colour.name, {})[v.size] = v.stock
        if stock:
            products.append(
                {
                    "id": p.slug,
                    "name": p.name,
                    "cat": p.category.slug,
                    "text": p.description,
                    "price": p.price,
                    "was": p.was_price or 0,
                    "who": p.audience,
                    "tag": p.badge,
                    "art": p.art,
                    "photo": p.photo.url if p.photo else "",
                    "cols": list(stock),
                    "sizes": sorted({s for c in stock.values() for s in c}, key=size_key),
                    "stock": stock,
                }
            )
    used = {p["cat"] for p in products}
    promo = DiscountCode.usable().filter(show_on_home=True).first()
    return {
        "products": products,
        "colours": {n: h for n, (_, h) in sorted(colours.items(), key=lambda c: c[1][0])},
        "categories": [
            {"slug": c.slug, "name": c.name, "back": c.backdrop} for c in Category.objects.all() if c.slug in used
        ],
        "zones": [{"id": z.id, "name": z.name, "time": z.time, "price": z.price} for z in DeliveryZone.objects.all()],
        "free": StoreSettings.load().free_delivery_from,
        "promo": {"code": promo.code, "percent": promo.percent} if promo else None,
    }


@ensure_csrf_cookie
@require_GET
def home(request):
    return render(request, "shop/store.html", {"data": store_data(), "s": StoreSettings.load()})


@require_GET
def api_store(request):
    return JsonResponse(store_data())


def fail(message, status=400, **extra):
    return JsonResponse({"error": message, **extra}, status=status)


def json_post(limit):
    """Read a JSON body, and allow `limit` calls a minute from one address."""

    def deco(view):
        @require_POST
        @wraps(view)
        def inner(request):
            key = f"{view.__name__}:{request.META.get('REMOTE_ADDR')}:{int(timezone.now().timestamp() // 60)}"
            cache.add(key, 0, 90)
            if cache.incr(key) > limit:
                return fail("Too many tries. Wait a minute, then try again.", 429)
            try:
                body = json.loads(request.body)
            except ValueError:
                body = None
            if not isinstance(body, dict):
                return fail("The request could not be read.")
            return view(request, body)

        return inner

    return deco


def text(body, key):
    return str(body.get(key) or "").strip()


@json_post(20)
def api_code(request, body):
    code = DiscountCode.usable().filter(code=text(body, "code").upper()).first()
    return (
        JsonResponse({"code": code.code, "percent": code.percent})
        if code
        else fail("That code isn't valid. Check the spelling.", 404)
    )


def order_json(o):
    return {
        "no": o.number,
        "when": timezone.localtime(o.created).strftime("%d %B %Y").lstrip("0"),
        "status": o.status,
        "name": o.name,
        "phone": o.phone,
        "addr": o.address,
        "city": o.city,
        "zone": o.zone,
        "t": {"sub": o.subtotal, "off": o.discount, "ship": o.delivery, "all": o.total},
        "items": [
            {"id": i.slug, "name": i.product_name, "c": i.colour, "s": i.size, "q": i.quantity, "price": i.price}
            for i in o.items.all()
        ],
    }


@json_post(20)
def api_track(request, body):
    o = Order.objects.filter(number=text(body, "number").upper(), phone=clean_phone(text(body, "phone"))).first()
    return (
        JsonResponse(order_json(o))
        if o
        else fail("No order matches that number and mobile. Check both and try again.", 404)
    )


class Problem(Exception):
    """Something the shopper has to fix before the order can be placed."""


@json_post(10)
def api_order(request, body):
    f = {k: text(body, k) for k in ("name", "email", "addr", "city", "note")}
    phone, errors = clean_phone(text(body, "phone")), {}
    if not f["name"]:
        errors["name"] = "Enter your full name."
    if not re.fullmatch(r"01[3-9][0-9]{8}", phone):
        errors["phone"] = "Enter an 11-digit mobile number starting 01."
    if f["email"]:
        try:
            validate_email(f["email"])
        except ValidationError:
            errors["email"] = "Check the email address."
    if not f["addr"]:
        errors["addr"] = "Enter your street address."
    if not f["city"]:
        errors["city"] = "Enter your city or district."
    for key, limit in (("name", 80), ("email", 254), ("addr", 200), ("city", 60), ("note", 200)):
        if len(f[key]) > limit:
            errors[key] = f"Use {limit} characters or fewer."
    if errors:
        return fail("Check the marked fields.", fields=errors)
    try:
        area, wanted = int(body["area"]), {}
        for i in body["items"]:
            if type(i["q"]) is not int or not 1 <= i["q"] <= MAX_EACH:
                raise ValueError
            key = (str(i["id"]), str(i["c"]), str(i["s"]))
            wanted[key] = wanted.get(key, 0) + i["q"]
        if not 1 <= len(wanted) <= 50 or max(wanted.values()) > MAX_EACH:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError):
        return fail("Your cart could not be read. Reload the page and try again.")
    zone = DeliveryZone.objects.filter(pk=area).first()
    if not zone:
        return fail("Choose a delivery area.", refresh=True)
    try:
        order = place(f, phone, zone, wanted, text(body, "code").upper(), body.get("total"))
    except Problem as p:
        return fail(str(p), 409, refresh=True)
    return JsonResponse(order_json(order), status=201)


@transaction.atomic
def place(f, phone, zone, wanted, code_text, shown_total):
    """Prices, discount and delivery all come from the database, never from the browser."""
    lines = []
    for (slug, colour, size), q in wanted.items():
        v = (
            Variant.objects.select_related("product", "colour")
            .filter(product__slug=slug, product__active=True, colour__name=colour, size=size)
            .first()
        )
        if not v:
            raise Problem("An item in your cart is no longer sold. Remove it to continue.")
        # The check and the change are one step, so two shoppers can't both buy the last one.
        if not Variant.objects.filter(pk=v.pk, stock__gte=q).update(stock=F("stock") - q):
            left = Variant.objects.get(pk=v.pk).stock
            raise Problem(
                f"{v.product.name} in {colour}, {size}: "
                + (f"only {left} left. Lower the quantity." if left else "just sold out. Remove it to continue.")
            )
        lines.append((v, q))
    code = DiscountCode.usable().filter(code=code_text).first() if code_text else None
    if code_text and not code:
        raise Problem("Your discount code has expired. Clear it to continue.")
    sub = sum(v.product.price * q for v, q in lines)
    off = (sub * code.percent + 50) // 100 if code else 0  # rounds halves up, like the browser
    ship = 0 if sub - off >= StoreSettings.load().free_delivery_from else zone.price
    total = sub - off + ship
    if shown_total != total:
        raise Problem(
            "Prices have changed since you opened this page. Check the new total, then place your order again."
        )
    order = Order.objects.create(
        name=f["name"],
        phone=phone,
        email=f["email"],
        address=f["addr"],
        city=f["city"],
        note=f["note"],
        zone=zone.name,
        code=code.code if code else "",
        subtotal=sub,
        discount=off,
        delivery=ship,
        total=total,
    )
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            variant=v,
            product_name=v.product.name,
            slug=v.product.slug,
            colour=v.colour.name,
            size=v.size,
            price=v.product.price,
            quantity=q,
        )
        for v, q in lines
    )
    return order
