import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('bookings', '0003_repair_empty_shop_open_days')]
    operations = [
        migrations.AddField(
            model_name='shop', name='logo',
            field=models.FileField(blank=True, upload_to='shops/logos/', validators=[django.core.validators.FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])]),
        ),
        migrations.AddField(
            model_name='shop', name='photo',
            field=models.FileField(blank=True, upload_to='shops/photos/', validators=[django.core.validators.FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])]),
        ),
    ]
