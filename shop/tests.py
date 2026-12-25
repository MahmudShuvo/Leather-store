"""Run with: python manage.py test"""

import io
import json
import re
import tempfile

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from .models import Colour, DeliveryZone, DiscountCode, Order, Product, Variant


class StoreTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_store", interactive=False, stdout=io.StringIO())
        cls.zone = DeliveryZone.objects.get(name="Inside Dhaka")
        cls.belt = Variant.objects.get(product__slug="dress-belt", colour__name="Black", size="34")
        cls.admin = get_user_model().objects.create_superuser("boss", password="x-Long-pass-1")

    def setUp(self):
        cache.clear()

    def post(self, url, body, **kw):
        return self.client.post(url, json.dumps(body), content_type="application/json", **kw)

    def order(self, q=1, total=1980, **kw):
        return self.post(
            "/api/orders",
            {
                "name": "Rahim",
                "phone": "+880 1712-345678",
                "addr": "Road 5",
                "city": "Dhaka",
                "area": self.zone.id,
                "items": [{"id": "dress-belt", "c": "Black", "s": "34", "q": q}],
                "total": total,
                **kw,
            },
        )

    def stock(self):
        self.belt.refresh_from_db()
        return self.belt.stock

    def test_order_takes_stock_and_can_be_tracked(self):
        r = self.order(2, 3880)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.stock(), 8)
        no = r.json()["no"]
        self.assertEqual(
            self.post("/api/track", {"number": no.lower(), "phone": "01712345678"}).json()["status"], "placed"
        )
        self.assertEqual(self.post("/api/track", {"number": no, "phone": "01712345679"}).status_code, 404)

    def test_browser_cannot_set_the_price(self):
        self.assertEqual(self.order(1, 1).status_code, 409)
        self.assertEqual((Order.objects.count(), self.stock()), (0, 10))

    def test_cannot_oversell(self):
        Variant.objects.filter(pk=self.belt.pk).update(stock=1)
        r = self.order(2, 3880)
        self.assertEqual(r.status_code, 409)
        self.assertIn("only 1 left", r.json()["error"])
        self.assertEqual((Order.objects.count(), self.stock()), (0, 1))

    def test_discount_and_free_delivery(self):
        self.assertEqual(
            self.order(1, 1790, code="first10").json()["t"], {"sub": 1900, "off": 190, "ship": 80, "all": 1790}
        )
        self.assertEqual(self.order(3, 5700).json()["t"]["ship"], 0)
        DiscountCode.objects.update(active=False)
        self.assertEqual(self.order(1, 1790, code="FIRST10").status_code, 409)

    def test_bad_input(self):
        self.assertIn("phone", self.order(phone="123").json()["fields"])
        for items in (
            None,
            [],
            [{"id": "dress-belt", "c": "Black", "s": "34", "q": -1}],
            [{"id": "dress-belt", "c": "Black", "s": "34", "q": True}],
            "x",
        ):
            self.assertEqual(self.order(items=items).status_code, 400)
        self.assertEqual(self.order(area=float("inf")).status_code, 400)
        self.assertEqual(self.client.post("/api/orders", "nope", content_type="application/json").status_code, 400)

    def test_csrf_and_rate_limit(self):
        self.assertEqual(
            Client(enforce_csrf_checks=True).post("/api/orders", "{}", content_type="application/json").status_code, 403
        )
        codes = [self.post("/api/track", {}).status_code for _ in range(21)]
        self.assertEqual((codes[0], codes[-1]), (404, 429))

    def test_cancel_restocks_once_and_is_final(self):
        o = Order.objects.get(number=self.order(2, 3880).json()["no"])
        o.set_status("cancelled")
        o.set_status("cancelled")
        self.assertEqual(self.stock(), 10)
        with self.assertRaises(ValidationError):
            o.set_status("placed")

    def test_admin_order_pages(self):
        o = Order.objects.get(number=self.order(name="=1+1").json()["no"])
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/admin/"), "orders to pack")
        self.assertEqual(self.client.get(f"/admin/shop/order/{o.pk}/change/").status_code, 200)
        r = self.client.post("/admin/shop/order/", {"action": "export_csv", "_selected_action": [o.pk]})
        self.assertIn("'=1+1", r.content.decode())
        form = {
            "status": "cancelled",
            "name": "Karim",
            "phone": o.phone,
            "email": "",
            "address": o.address,
            "city": o.city,
            "note": "",
            "items-TOTAL_FORMS": 1,
            "items-INITIAL_FORMS": 1,
            "items-0-id": o.items.get().pk,
            "items-0-order": o.pk,
        }
        self.assertEqual(self.client.post(f"/admin/shop/order/{o.pk}/change/", form).status_code, 302)
        o.refresh_from_db()
        self.assertEqual((o.status, o.name, self.stock()), ("cancelled", "Karim", 10))

    def test_every_admin_page_opens(self):
        self.client.force_login(self.admin)
        for m in ("product", "variant", "order", "category", "colour", "deliveryzone", "discountcode", "storesettings"):
            self.assertEqual(self.client.get(f"/admin/shop/{m}/").status_code, 200, m)
        for m in ("product", "category", "colour", "discountcode"):
            self.assertEqual(self.client.get(f"/admin/shop/{m}/add/").status_code, 200, m)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_add_product_with_many_sizes(self):
        self.client.force_login(self.admin)
        tan = Colour.objects.get(name="Tan")
        r = self.client.post(
            "/admin/shop/product/add/",
            {
                "name": "Derby",
                "slug": "derby",
                "category": Product.objects.first().category_id,
                "audience": "Men",
                "description": "</script><b>x",
                "price": 5000,
                "art": "oxford",
                "active": "on",
                "position": 0,
                "add_colours": [tan.pk],
                "add_sizes": "10, 9, 10",
                "add_stock": 4,
                "variants-TOTAL_FORMS": 0,
                "variants-INITIAL_FORMS": 0,
            },
        )
        self.assertEqual(r.status_code, 302)
        p = next(p for p in self.client.get("/api/store").json()["products"] if p["id"] == "derby")
        self.assertEqual((p["sizes"], p["stock"]), (["9", "10"], {"Tan": {"10": 4, "9": 4}}))
        self.assertNotIn("</script><b>", self.client.get("/").content.decode())

    def test_store_page(self):
        html = self.client.get("/").content.decode()
        data = json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>', html, re.S).group(1))
        self.assertEqual((len(data["products"]), len(data["categories"])), (24, 6))
