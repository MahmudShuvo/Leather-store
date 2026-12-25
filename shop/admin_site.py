from django.contrib.admin import AdminSite
from django.db.models import Sum
from django.utils import timezone


class StoreAdminSite(AdminSite):
    site_header = "Phor store admin"
    site_title = "Phor admin"
    index_title = "Overview"
    index_template = "admin/store_index.html"

    def index(self, request, extra_context=None):
        from .models import LOW_STOCK, Order, Variant

        today = timezone.localdate()
        ctx = {}
        if request.user.has_perm("shop.view_order"):
            live = Order.objects.exclude(status=Order.CANCELLED)
            ctx.update(
                to_pack=Order.objects.filter(status=Order.PLACED).count(),
                today_count=live.filter(created__date=today).count(),
                month_sales=live.filter(created__year=today.year, created__month=today.month).aggregate(t=Sum("total"))[
                    "t"
                ]
                or 0,
                recent=Order.objects.all()[:6],
            )
        if request.user.has_perm("shop.view_variant"):
            low = (
                Variant.objects.filter(stock__lte=LOW_STOCK)
                .select_related("product", "colour")
                .order_by("stock", "product__name")
            )
            ctx.update(low_count=low.count(), low=low[:8])
        return super().index(request, {**ctx, **(extra_context or {})})
