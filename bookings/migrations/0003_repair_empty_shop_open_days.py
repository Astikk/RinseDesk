from django.db import migrations


def restore_weekly_schedule(apps, schema_editor):
    Shop = apps.get_model('bookings', 'Shop')
    Shop.objects.filter(open_days=[]).update(open_days=[0, 1, 2, 3, 4, 5, 6])


class Migration(migrations.Migration):
    dependencies = [('bookings', '0002_shop_open_days')]

    operations = [migrations.RunPython(restore_weekly_schedule, migrations.RunPython.noop)]
