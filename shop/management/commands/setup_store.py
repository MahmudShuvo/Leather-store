"""python manage.py setup_store: make the database, add the sample products, make your admin login. Safe to run again."""

import sys

from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, call_command
from django.db import transaction

from shop.models import Category, Colour, DeliveryZone, DiscountCode, Product, StoreSettings, Variant

# fmt: off
COLOURS = {"Tan": "#b8692c", "Cognac": "#96421d", "Oxblood": "#701a26", "Black": "#2d282a", "Chocolate": "#55301f", "Navy": "#2a3b5c", "Olive": "#5f6038", "Sand": "#cfa878", "White": "#efebe6"}
CATEGORIES = [("shoes", "Shoes", "#f4c9c3"), ("belts", "Belts", "#f6bb3f"), ("bags", "Bags", "#ecdcd8"), ("wallets", "Wallets", "#f4c9c3"), ("jackets", "Jackets", "#ecdcd8"), ("accessories", "Accessories", "#f6bb3f")]
M, W, B, J = ["40", "41", "42", "43", "44", "45"], ["36", "37", "38", "39", "40"], ["30", "32", "34", "36", "38", "40"], ["S", "M", "L", "XL", "XXL"]
# link name, name, category, drawing, price, old price, colours, sizes, for, description, badge, sold-out sizes
PRODUCTS = [
    ['penny-loafer','Penny loafer','shoes','loafer',5400,0,'Tan Oxblood Black',M,'Men','A slip-on with a hand-sewn apron and a leather sole. Wear it with or without socks.','best',['45']],
    ['cap-toe-oxford','Cap-toe oxford','shoes','oxford',6200,0,'Black Cognac Chocolate',M,'Men','Closed lacing and a plain cap toe, for suits, interviews and weddings.','',['40']],
    ['chelsea-boot','Chelsea boot','shoes','chelsea',7400,8200,'Chocolate Black Tan',M,'Men','Pull-on boot with elastic sides and a stacked heel that can be resoled.','best',[]],
    ['lace-up-boot','Lace-up boot','shoes','boot',7900,0,'Cognac Olive Black',M,'Men','Six-eyelet boot on a lugged rubber sole, for wet streets and long days.','new',['44']],
    ['court-sneaker','Court sneaker','shoes','sneaker',4800,0,'White Sand Black Navy',['36','37','38','39',*M],'Unisex','A plain low-top in soft leather, on a stitched rubber cup sole.','best',[]],
    ['block-heel-pump','Block-heel pump','shoes','pump',5200,0,'Oxblood Black Sand',W,'Women','A 6 cm block heel with a padded insole you can stand on all day.','new',['36']],
    ['two-strap-slide','Two-strap slide','shoes','slide',2900,3400,'Chocolate Tan Black',['36','37','38','39',*M],'Unisex','Two buckled straps on a contoured cork footbed.','',[]],
    ['dress-belt','Classic dress belt','belts','belt',1900,0,'Black Cognac Chocolate',B,'Men','35 mm strap with stitched edges and a polished steel buckle.','best',[]],
    ['jeans-belt','Wide jeans belt','belts','beltw',2200,0,'Tan Olive Black',B,'Unisex','40 mm single-piece strap with a solid brass roller buckle.','',['30']],
    ['braided-belt','Braided belt','belts','braid',2400,0,'Cognac Navy Black',B,'Unisex','Woven by hand, so the pin fits anywhere along the strap.','new',[]],
    ['plate-belt','Plate buckle belt','belts','plate',2100,2500,'Black Oxblood',B,'Men','A flat plate buckle that sits smooth under a jacket.','',[]],
    ['day-tote','Day tote','bags','tote',6900,0,'Tan Oxblood Black',['One size'],'Women','Open-top tote that holds a 14-inch laptop, with a zipped inside pocket.','best',[]],
    ['city-backpack','City backpack','bags','pack',8400,0,'Chocolate Navy Black',['One size'],'Unisex','18 litres, padded 15-inch laptop sleeve and a buckled front pocket.','new',[]],
    ['work-briefcase','Work briefcase','bags','brief',8900,9800,'Cognac Black',['One size'],'Men','Flap-over case with two compartments and a removable shoulder strap.','',[]],
    ['half-moon-crossbody','Half-moon crossbody','bags','moon',4300,0,'Sand Oxblood Navy',['One size'],'Women','A curved zip bag for phone, keys and wallet, with an adjustable strap.','best',[]],
    ['weekend-duffel','Weekend duffel','bags','duffel',11500,0,'Chocolate Tan Black',['One size'],'Unisex','38 litres, sized for a weekend away.','best',[]],
    ['bifold-wallet','Bifold wallet','wallets','bifold',1600,0,'Tan Oxblood Black Navy',['One size'],'Men','Six card slots and two note pockets, 9 mm thick when empty.','best',[]],
    ['card-holder','Slim card holder','wallets','card',900,0,'Oxblood Olive Black Sand',['One size'],'Unisex','Four slots and a middle pocket for folded notes.','',[]],
    ['long-wallet','Zip-round long wallet','wallets','long',2300,2700,'Sand Oxblood Black',['One size'],'Women','Twelve card slots, a coin pocket and room for a phone.','',[]],
    ['biker-jacket','Biker jacket','jackets','biker',16500,0,'Black Oxblood',J,'Unisex','Offset zip, belted hem and zipped cuffs in 1.1 mm cowhide.','new',['XXL']],
    ['racer-jacket','Café racer jacket','jackets','racer',14900,17500,'Cognac Black Chocolate',J,'Men','Band collar and a straight zip in soft goat leather.','new',['S']],
    ['watch-strap','Watch strap','accessories','watch',1100,0,'Tan Black Navy',['18 mm','20 mm','22 mm'],'Unisex','Quick-release strap with a stitched edge. Watch not included.','',[]],
    ['laptop-sleeve','Laptop sleeve','accessories','sleeve',3200,0,'Tan Chocolate Navy',['13 inch','14 inch','16 inch'],'Unisex','Felt-lined sleeve with a tuck-in flap.','',[]],
    ['key-fob','Loop key fob','accessories','fob',450,0,'Oxblood Tan Navy Black',['One size'],'Unisex','A riveted loop with a solid brass split ring.','',[]],
]
# fmt: on


class Command(BaseCommand):
    help = "Create the database, sample products and your admin login."

    def add_arguments(self, parser):
        parser.add_argument(
            "--noinput", "--no-input", action="store_false", dest="interactive", help="Don't ask for an admin login."
        )

    def handle(self, *args, **options):
        call_command("migrate", verbosity=0)
        if not StoreSettings.objects.exists():
            self.seed()
            self.stdout.write(self.style.SUCCESS(f"Added {len(PRODUCTS)} sample products."))
        if (
            options["interactive"]
            and sys.stdin.isatty()
            and not get_user_model().objects.filter(is_superuser=True).exists()
        ):
            self.stdout.write(
                "\nChoose a username and password for the admin site. The password stays hidden while you type."
            )
            call_command("createsuperuser")

    @transaction.atomic
    def seed(self):
        colours = {n: Colour.objects.create(name=n, hex=h) for n, h in COLOURS.items()}
        cats = {
            s: Category.objects.create(slug=s, name=n, backdrop=b, position=i) for i, (s, n, b) in enumerate(CATEGORIES)
        }
        for pos, (slug, name, cat, art, price, was, cols, sizes, who, text, badge, out) in enumerate(PRODUCTS):
            p = Product.objects.create(
                slug=slug,
                name=name,
                category=cats[cat],
                art=art,
                price=price,
                was_price=was or None,
                audience=who,
                description=text,
                badge=badge,
                position=pos,
            )
            Variant.objects.bulk_create(
                Variant(product=p, colour=colours[c], size=s, stock=0 if s in out else 10)
                for c in cols.split()
                for s in sizes
            )
        DeliveryZone.objects.create(name="Inside Dhaka", time="1 to 2 days", price=80, position=0)
        DeliveryZone.objects.create(name="Outside Dhaka", time="3 to 5 days", price=140, position=1)
        DiscountCode.objects.create(code="FIRST10", percent=10, show_on_home=True)
        StoreSettings.objects.create(
            notice="Sample products and prices. Change them in the admin site before you open.",
            phone="+880 1555 000 555",
            email="hello@phor.example",
            hours="Saturday to Thursday, 10am to 8pm",
        )
