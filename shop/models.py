import re
import secrets

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

LOW_STOCK = 3
# These words are pages in the storefront, so a category can't use them as its link.
RESERVED = {"home", "shop", "saved", "checkout", "orders", "thanks", "delivery", "sizing", "care", "cart"}
hex_colour = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a colour code such as #b8692c.")
_LETTER_SIZES = ["XS", "S", "M", "L", "XL", "XXL", "3XL"]


def size_key(size):
    if size in _LETTER_SIZES:
        return (1, _LETTER_SIZES.index(size), size)
    m = re.match(r"\d+", size)
    return (0, int(m.group()), size) if m else (2, 0, size)


def clean_phone(value):
    """01712-345678 and +880 1712 345678 both become 01712345678."""
    return re.sub(r"^\+?88(?=01)", "", re.sub(r"[\s-]", "", str(value)))


class StoreSettings(models.Model):
    notice = models.CharField(
        "bar at the top of the store", max_length=140, blank=True, help_text="Leave empty to hide it."
    )
    free_delivery_from = models.PositiveIntegerField("free delivery from (Tk)", default=5000)
    phone = models.CharField(max_length=30)
    email = models.EmailField()
    hours = models.CharField("opening hours", max_length=80)

    class Meta:
        verbose_name = verbose_name_plural = "store settings"

    def __str__(self):
        return "Store settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(phone="", email="", hours="")


class Category(models.Model):
    name = models.CharField(max_length=40)
    slug = models.SlugField("link name", unique=True)
    backdrop = models.CharField("picture background", max_length=7, default="#f4c9c3", validators=[hex_colour])
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def clean(self):
        if self.slug and (self.slug in RESERVED or self.slug.startswith("p-")):
            raise ValidationError({"slug": "The store already uses that link. Choose another."})


class Colour(models.Model):
    name = models.CharField(max_length=30, unique=True)
    hex = models.CharField("colour code", max_length=7, validators=[hex_colour])

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Product(models.Model):
    ART = [
        ("loafer", "Loafer"),
        ("oxford", "Oxford"),
        ("chelsea", "Chelsea boot"),
        ("boot", "Lace-up boot"),
        ("sneaker", "Sneaker"),
        ("pump", "Heeled pump"),
        ("slide", "Slide"),
        ("belt", "Belt, steel buckle"),
        ("beltw", "Belt, brass buckle"),
        ("braid", "Braided belt"),
        ("plate", "Belt, plate buckle"),
        ("tote", "Tote"),
        ("pack", "Backpack"),
        ("brief", "Briefcase"),
        ("moon", "Crossbody"),
        ("duffel", "Duffel"),
        ("bifold", "Bifold wallet"),
        ("card", "Card holder"),
        ("long", "Long wallet"),
        ("biker", "Biker jacket"),
        ("racer", "Racer jacket"),
        ("watch", "Watch strap"),
        ("sleeve", "Laptop sleeve"),
        ("fob", "Key fob"),
    ]
    name = models.CharField(max_length=80)
    slug = models.SlugField("link name", unique=True)
    category = models.ForeignKey(Category, models.PROTECT, related_name="products")
    description = models.TextField()
    price = models.PositiveIntegerField("price (Tk)", validators=[MinValueValidator(1)])
    was_price = models.PositiveIntegerField(
        "old price (Tk)", null=True, blank=True, help_text="Fill in to show the product as reduced."
    )
    audience = models.CharField(
        "for", max_length=6, choices=[(x, x) for x in ("Men", "Women", "Unisex")], default="Unisex"
    )
    photo = models.ImageField(
        upload_to="products/", blank=True, help_text="Square photos look best. Shown instead of the drawing."
    )
    art = models.CharField("drawing", max_length=10, choices=ART, help_text="Used when there is no photo.")
    badge = models.CharField(max_length=4, blank=True, choices=[("best", "Featured on the home page"), ("new", "New")])
    active = models.BooleanField("in the store", default=True, help_text="Untick to hide it.")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.was_price and self.price and self.was_price <= self.price:
            raise ValidationError({"was_price": "The old price must be higher than the price."})


class Variant(models.Model):
    product = models.ForeignKey(Product, models.CASCADE, related_name="variants")
    colour = models.ForeignKey(Colour, models.PROTECT)
    size = models.CharField(max_length=20, default="One size")
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["id"]
        verbose_name = "stock line"
        verbose_name_plural = "stock"
        constraints = [
            models.UniqueConstraint(fields=["product", "colour", "size"], name="one_row_per_colour_and_size")
        ]

    def __str__(self):
        return f"{self.product}, {self.colour}, {self.size}"


class DeliveryZone(models.Model):
    name = models.CharField(max_length=40)
    time = models.CharField("delivery time", max_length=40)
    price = models.PositiveIntegerField("price (Tk)")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class DiscountCode(models.Model):
    code = models.CharField(
        max_length=20, unique=True, validators=[RegexValidator(r"^[A-Z0-9]+$", "Use capital letters and numbers only.")]
    )
    percent = models.PositiveSmallIntegerField("percent off", validators=[MinValueValidator(1), MaxValueValidator(100)])
    active = models.BooleanField(default=True)
    expires = models.DateField("last day", null=True, blank=True)
    show_on_home = models.BooleanField("advertise on the home page", default=False)

    def __str__(self):
        return self.code

    @classmethod
    def usable(cls):
        return cls.objects.filter(active=True).filter(Q(expires=None) | Q(expires__gte=timezone.localdate()))


def order_number():
    return "PH-" + "".join(secrets.choice("0123456789") for _ in range(8))


class Order(models.Model):
    PLACED, PACKED, COURIER, DELIVERED, CANCELLED = "placed", "packed", "courier", "delivered", "cancelled"
    STATUS = [
        (PLACED, "Order placed"),
        (PACKED, "Packed"),
        (COURIER, "With courier"),
        (DELIVERED, "Delivered"),
        (CANCELLED, "Cancelled"),
    ]
    number = models.CharField(max_length=12, unique=True, default=order_number, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS, default=PLACED)
    paid = models.BooleanField("cash received", default=False)
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=60)
    note = models.CharField("delivery note", max_length=200, blank=True)
    zone = models.CharField("delivery area", max_length=40)
    code = models.CharField("discount code", max_length=20, blank=True)
    subtotal = models.PositiveIntegerField()
    discount = models.PositiveIntegerField(default=0)
    delivery = models.PositiveIntegerField()
    total = models.PositiveIntegerField("total (Tk)")

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        return self.number

    def clean(self):
        self.phone = clean_phone(self.phone or "")

    @transaction.atomic
    def set_status(self, new):
        """Change the status. Cancelling puts the items back in stock, once, and is final."""
        now = Order.objects.select_for_update().get(pk=self.pk).status
        if now == self.CANCELLED and new != self.CANCELLED:
            raise ValidationError("A cancelled order can't be reopened. Its items are already back in stock.")
        if new == self.CANCELLED and now != self.CANCELLED:
            for item in self.items.exclude(variant=None):
                Variant.objects.filter(pk=item.variant_id).update(stock=F("stock") + item.quantity)
        Order.objects.filter(pk=self.pk).update(status=new)
        self.status = new


class OrderItem(models.Model):
    """Name and price are copied, so later product edits don't change old orders."""

    order = models.ForeignKey(Order, models.CASCADE, related_name="items")
    variant = models.ForeignKey(Variant, models.SET_NULL, null=True, blank=True)
    product_name = models.CharField("product", max_length=80)
    slug = models.CharField(max_length=50)
    colour = models.CharField(max_length=30)
    size = models.CharField(max_length=20)
    price = models.PositiveIntegerField("price each (Tk)")
    quantity = models.PositiveSmallIntegerField()

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"

    @property
    def line_total(self):
        return self.price * self.quantity
