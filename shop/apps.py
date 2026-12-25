from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class ShopConfig(AppConfig):
    name = "shop"
    verbose_name = "Store"


class StoreAdminConfig(AdminConfig):
    default_site = "shop.admin_site.StoreAdminSite"
