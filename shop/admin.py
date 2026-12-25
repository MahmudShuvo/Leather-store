import csv

from django import forms
from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    LOW_STOCK,
    Category,
    Colour,
    DeliveryZone,
    DiscountCode,
    Order,
    OrderItem,
    Product,
    StoreSettings,
    Variant,
)


class ProductForm(forms.ModelForm):
    add_colours = forms.ModelMultipleChoiceField(
        Colour.objects.all(), required=False, label="Colours", widget=forms.CheckboxSelectMultiple
    )
    add_sizes = forms.CharField(
        required=False, label="Sizes", help_text="Separate with commas, such as 40, 41, 42. Leave empty for One size."
    )
    add_stock = forms.IntegerField(required=False, min_value=0, initial=10, label="Stock for each")

    class Meta:
        model = Product
        fields = "__all__"

    def clean_add_sizes(self):
        sizes = list(dict.fromkeys(s.strip() for s in self.cleaned_data["add_sizes"].split(",") if s.strip()))
        if any(len(s) > 20 for s in sizes):
            raise forms.ValidationError("Each size can be 20 characters at most.")
        return sizes


class VariantInline(admin.TabularInline):
    model = Variant
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductForm
    inlines = [VariantInline]
    list_display = ["name", "category", "price", "was_price", "in_stock", "badge", "active"]
    list_editable = ["price", "was_price", "badge", "active"]
    list_filter = ["active", "category", "audience", "badge"]
    search_fields = ["name", "description"]
    prepopulated_fields = {"slug": ["name"]}
    save_on_top = True
    fieldsets = [
        (None, {"fields": ["name", "slug", "category", "audience", "description"]}),
        ("Price", {"fields": [("price", "was_price")]}),
        ("Picture", {"fields": ["photo", "art"]}),
        ("Where it shows", {"fields": ["active", "badge", "position"]}),
        (
            "Add many colours and sizes at once",
            {
                "fields": ["add_colours", "add_sizes", "add_stock"],
                "description": "Tick colours, type sizes and save. Every combination is added to the stock table. Existing rows keep their stock.",
            },
        ),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("variants")

    def get_changelist_form(self, request, **kwargs):
        return super().get_changelist_form(request, **{**kwargs, "form": forms.ModelForm})

    @admin.display(description="stock")
    def in_stock(self, obj):
        n = [v.stock for v in obj.variants.all()]
        low = sum(s <= LOW_STOCK for s in n)
        return f"{sum(n)} ({low} low)" if low else str(sum(n))

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        d = form.cleaned_data
        for colour in d.get("add_colours") or []:
            for size in d.get("add_sizes") or ["One size"]:
                Variant.objects.get_or_create(
                    product=form.instance, colour=colour, size=size, defaults={"stock": d.get("add_stock") or 0}
                )


class StockFilter(admin.SimpleListFilter):
    title, parameter_name = "stock level", "level"

    def lookups(self, request, model_admin):
        return [("out", "Sold out"), ("low", f"{LOW_STOCK} or fewer")]

    def queryset(self, request, qs):
        return (
            qs.filter(stock=0)
            if self.value() == "out"
            else qs.filter(stock__lte=LOW_STOCK)
            if self.value() == "low"
            else qs
        )


@admin.register(Variant)
class VariantAdmin(admin.ModelAdmin):
    list_display = ["product", "colour", "size", "stock"]
    list_editable = ["stock"]
    list_filter = [StockFilter, "product__category", "colour"]
    search_fields = ["product__name", "size"]
    list_select_related = ["product", "colour"]
    autocomplete_fields = ["product"]


class ItemInline(admin.TabularInline):
    model = OrderItem
    fields = readonly_fields = ["product_name", "colour", "size", "quantity", "price", "line"]
    can_delete = False
    extra = 0

    @admin.display(description="line total (Tk)")
    def line(self, obj):
        return obj.line_total

    def has_add_permission(self, request, obj=None):
        return False


def status_action(status, label, description):
    def run(self, request, queryset):
        done = skipped = 0
        for order in queryset:
            if order.status == Order.CANCELLED:
                skipped += 1
            else:
                order.set_status(status)
                done += 1
        if done:
            self.message_user(request, f"Changed to {label}: {done}.")
        if skipped:
            self.message_user(request, f"Cancelled orders left as they are: {skipped}.", messages.WARNING)

    run.__name__ = f"mark_{status}"
    return admin.action(description=description, permissions=["change"])(run)


def cell(value):
    """Stop a spreadsheet from running customer text as a formula."""
    s = str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["number", "state", "name", "phone", "total", "paid", "city", "created"]
    list_editable = ["paid"]
    list_filter = ["status", "paid", "created", "zone"]
    search_fields = ["number", "name", "phone", "email"]
    date_hierarchy = "created"
    inlines = [ItemInline]
    actions = ["mark_packed", "mark_courier", "mark_delivered", "mark_cancelled", "export_csv"]
    fieldsets = [
        (None, {"fields": [("number", "created"), ("status", "paid")]}),
        ("Customer", {"fields": [("name", "phone", "email"), "address", ("city", "zone"), "note"]}),
        ("Amounts (Tk)", {"fields": [("subtotal", "discount", "code"), ("delivery", "total")]}),
    ]
    readonly_fields = ["number", "created", "zone", "subtotal", "discount", "code", "delivery", "total"]
    mark_packed = status_action(Order.PACKED, "packed", "Mark as packed")
    mark_courier = status_action(Order.COURIER, "with courier", "Mark as with courier")
    mark_delivered = status_action(Order.DELIVERED, "delivered", "Mark as delivered")
    mark_cancelled = status_action(Order.CANCELLED, "cancelled", "Cancel and put items back in stock")

    @admin.display(description="status", ordering="status")
    def state(self, obj):
        return format_html('<span class="st st-{}">{}</span>', obj.status, obj.get_status_display())

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (["status"] if obj and obj.status == Order.CANCELLED else [])

    def save_model(self, request, obj, form, change):
        # Status goes through set_status, so that cancelling restocks the items.
        obj.save(update_fields=[f for f in form.changed_data if f != "status"])
        if "status" in form.changed_data:
            obj.set_status(form.cleaned_data["status"])

    @admin.action(description="Export to a spreadsheet (CSV)", permissions=["view"])
    def export_csv(self, request, queryset):
        r = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = 'attachment; filename="orders.csv"'
        w = csv.writer(r)
        w.writerow(
            [
                "Order",
                "Date",
                "Status",
                "Cash received",
                "Name",
                "Phone",
                "Address",
                "City",
                "Area",
                "Items",
                "Total Tk",
            ]
        )
        for o in queryset.prefetch_related("items"):
            items = "; ".join(f"{i.quantity} x {i.product_name} ({i.colour}, {i.size})" for i in o.items.all())
            w.writerow(
                [
                    cell(x)
                    for x in (
                        o.number,
                        timezone.localtime(o.created).strftime("%Y-%m-%d %H:%M"),
                        o.get_status_display(),
                        "Yes" if o.paid else "No",
                        o.name,
                        o.phone,
                        o.address,
                        o.city,
                        o.zone,
                        items,
                        o.total,
                    )
                ]
            )
        return r

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ColourPicker(admin.ModelAdmin):
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name in ("hex", "backdrop"):
            kwargs["widget"] = forms.TextInput(attrs={"type": "color"})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


@admin.register(Category)
class CategoryAdmin(ColourPicker):
    list_display = ["name", "slug", "position"]
    list_editable = ["position"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Colour)
class ColourAdmin(ColourPicker):
    list_display = ["name", "hex", "swatch"]

    @admin.display(description="looks like")
    def swatch(self, obj):
        return format_html(
            '<span style="display:inline-block;width:40px;height:18px;border-radius:3px;background:{}"></span>', obj.hex
        )


@admin.register(DeliveryZone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ["name", "time", "price", "position"]
    list_editable = ["time", "price", "position"]


@admin.register(DiscountCode)
class CodeAdmin(admin.ModelAdmin):
    list_display = ["code", "percent", "active", "expires", "show_on_home"]
    list_editable = ["active"]


@admin.register(StoreSettings)
class SettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not StoreSettings.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False
