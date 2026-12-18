# RinseDesk

RinseDesk is a Django + Django REST Framework starter for independent car wash shops. One installation can host multiple shop tenants. Each shop owner gets an isolated operations dashboard; customers can browse shops, check live bay availability, and book a future appointment.

## Run locally on Windows

From PowerShell:

```powershell
cd outputs\carwash_platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Create a shop account at `/for-shops/sign-up/`. The setup creates one wash bay, an example exterior wash, and a 14-day product trial. Add more bays as needed from the owner dashboard. A shop's public page is available at `/shop/<shop-slug>/`. The superuser created with `createsuperuser` lands in the company console at `/platform/` after sign-in.

The company owner's **Company Console** is at `/platform/` and requires a Django superuser. It shows shop, plan, expiry, online status, and booking activity, and provides one-year renewal/activation and suspension controls. The technical Django admin is at `/admin/` for detailed record maintenance. Shop owners cannot change their own plan status or expiry.

## What is included

- Customer-facing shop directory with open/closed status, service list, prices, advance booking dates, and live slot availability.
- Guest booking with a unique confirmation reference. Each displayed start time can be booked once per shop; appointments at different start times may overlap only when a separate wash bay is free.
- Owner dashboard to close/reopen online booking, set customer-facing closure copy, change hours and slot interval, manage active services/prices/bays, and move appointments through booked, in-progress, completed, and canceled states.
- Per-shop time zones, hours, bays, services, settings, and bookings.
- Django password hashing and password validation, session-based REST authentication, CSRF protection for browser writes, same-origin Content Security Policy, secure cookie settings in production, HTTPS redirect/HSTS in production, owner-only permission checks, tenant-scoped querysets, ORM-based database access, and booking/signup throttles.
- Annual subscription state and expiry gate public listing and booking. The included platform-admin actions support manual activation and renewal.

## REST API

Public routes:

- `GET /api/shops/`
- `GET /api/shops/<slug>/`
- `GET /api/shops/<slug>/availability/?date=YYYY-MM-DD&service=<id>`
- `POST /api/bookings/` (CSRF-protected; rate-limited)

Authenticated shop-owner routes (session auth + CSRF on writes):

- `GET/PATCH /api/owner/shop/`
- `GET /api/owner/bookings/`
- `PATCH /api/owner/bookings/<id>/`
- `GET/POST /api/owner/services/`; `PATCH/DELETE /api/owner/services/<id>/`
- `GET/POST /api/owner/bays/`; `PATCH /api/owner/bays/<id>/`

All owner endpoints derive the tenant from the signed-in account. IDs from other shops are not accepted by the owner detail endpoints.

## Deployment and selling plans

SQLite is for local development only. For a real multi-shop deployment, use PostgreSQL, HTTPS, a shared production cache (such as Redis) for consistent throttling across web workers, protected backups, email delivery, monitoring, and a reverse proxy with request-size and login rate limits. Configure `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS`, the PostgreSQL variables in `.env.example`, and `DJANGO_CSRF_TRUSTED_ORIGINS`. Install dependencies, run migrations, run `collectstatic`, and serve with Gunicorn behind HTTPS. Keep `.env` secrets out of source control.

The plan model and admin renewal controls are included, but card/UPI collection, recurring billing, receipts, and automated renewal webhooks are not wired up. Add a payment provider and reconcile its signed webhooks before charging retailers or describing subscriptions as automatic. Booking confirmations are shown to the customer on screen and in the shop diary; email/SMS booking delivery is not configured. Password reset email uses the console in development; production needs the SMTP settings in `.env.example`.

Customers can create an account to leave or update one review per shop account. The review limit is account-based; it cannot prove a real-world person's identity if they create multiple accounts. Customers can find and cancel eligible future appointments with their confirmation reference and booking email.

## Local defaults

The project defaults to `Asia/Kolkata`, INR pricing, 09:00–18:00 opening hours, 30-minute slot starts, and a 30-day booking window. Shop owners can edit hours, slot intervals, services, prices, closure behavior, and wash-bay availability in their dashboard.
