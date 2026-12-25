# Phor store

A leather goods store with a Django backend and an admin site.

## Run it on Windows

1. Install Python 3.10 or newer from https://www.python.org/downloads/ if you don't have it. Tick "Add python.exe to PATH".
2. Double-click `start.bat`. The first run installs what it needs, adds the sample products and asks you to choose an admin username and password.
3. The store opens at http://127.0.0.1:8000/ and the admin site is at http://127.0.0.1:8000/admin/

Keep the window open while you use the store. Press Ctrl+C in it to stop. Next time, double-click `start.bat` again.

## Run it by hand

    py -3 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python manage.py setup_store
    .venv\Scripts\python manage.py runserver

- Port 8000 already in use: end the last line with `runserver 8001` and open that port instead.
- Forgot the admin password: `.venv\Scripts\python manage.py changepassword YOURNAME`
- `No matching distribution found` or a `401` during install: your pip is set to a private package index. Sign in to it again, or ask whoever manages it.

## Work on the code

    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python manage.py test
    .venv\Scripts\ruff check .
    .venv\Scripts\ruff format .
    npx prettier@3 --write shop/static/shop

The last line formats the JavaScript and CSS, and needs Node.js.

## What each admin page does

| Page | Use it to |
|---|---|
| Orders | See new orders, change their status, cancel, mark cash received, export to a spreadsheet |
| Products | Add products, upload photos, change prices, hide items |
| Stock | Update how many you have of each colour and size |
| Discount codes | Create codes, set the last day, advertise one on the home page |
| Delivery zones | Set areas, delivery times and prices |
| Store settings | Change the top bar, free delivery limit and contact details |

Cancelling an order puts its items back in stock and can't be undone.

## Where the code is

| File | What it does |
|---|---|
| `shop/models.py` | Database tables: products, stock, orders, codes |
| `shop/views.py` | The API: placing orders, checking codes, tracking |
| `shop/admin.py`, `shop/admin_site.py` | The admin site |
| `shop/templates/shop/store.html` | The page layout |
| `shop/static/shop/store.js` | How the store behaves |
| `shop/static/shop/store.css` | Colours and layout |
| `shop/static/shop/art.js` | The product drawings |
| `shop/tests.py` | Automated tests |

Your data is in `db.sqlite3` and your photos are in `media/`. Copy both to back up the store.

## Before you put it online

This setup is for your own computer. A live store also needs a host with HTTPS, `DEBUG=0`, `ALLOWED_HOSTS` set to your domain, a production web server for the app, static files and photos, and regular backups. PostgreSQL is a better database than SQLite once you have steady orders. Payment is cash on delivery only until you add a gateway.

| Environment variable | Default | What it does |
|---|---|---|
| `DEBUG` | `1` | Set to `0` on a live store |
| `ALLOWED_HOSTS` | empty | Your domains, separated by commas |
| `SECRET_KEY` | made on first run in `secret_key.txt` | Signs logins and cookies |
| `HTTPS` | `1` | With `DEBUG=0`, sends visitors to HTTPS and protects cookies |
| `BEHIND_PROXY` | `0` | Set to `1` if a proxy handles HTTPS and always sets `X-Forwarded-Proto` |

Order and tracking limits count tries per visitor address. Behind a proxy every visitor can look like one address, so set the limits in the proxy instead.
