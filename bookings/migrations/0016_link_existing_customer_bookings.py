from django.conf import settings
from django.db import migrations


def link_unique_customer_emails(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    Shop = apps.get_model('bookings', 'Shop')
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))
    owner_ids = Shop.objects.values_list('owner_id', flat=True)
    for booking in Booking.objects.filter(customer__isnull=True).only('id', 'customer_email').iterator():
        matches = User.objects.filter(email__iexact=booking.customer_email, is_superuser=False).exclude(pk__in=owner_ids)
        if matches.count() == 1:
            booking.customer_id = matches.values_list('pk', flat=True).first()
            booking.save(update_fields=['customer'])


class Migration(migrations.Migration):
    dependencies = [('bookings', '0015_booking_customer')]

    operations = [migrations.RunPython(link_unique_customer_emails, migrations.RunPython.noop)]
