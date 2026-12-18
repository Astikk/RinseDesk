from django.db import migrations


def copy_current_values(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    WalkInSale = apps.get_model('bookings', 'WalkInSale')
    for booking in Booking.objects.select_related('service', 'shop').iterator():
        booking.service_name_snapshot = booking.service.name
        booking.service_price_minor = booking.service.price_minor
        booking.currency = booking.shop.currency
        booking.save(update_fields=['service_name_snapshot', 'service_price_minor', 'currency'])
    for sale in WalkInSale.objects.select_related('shop').iterator():
        sale.currency = sale.shop.currency
        sale.save(update_fields=['currency'])


class Migration(migrations.Migration):
    dependencies = [('bookings', '0013_booking_currency_booking_service_name_snapshot_and_more')]

    operations = [migrations.RunPython(copy_current_values, migrations.RunPython.noop)]
