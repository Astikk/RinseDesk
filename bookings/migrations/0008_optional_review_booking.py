from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('bookings', '0007_shop_full_pause')]
    operations = [
        migrations.AlterField(model_name='shopreview', name='booking', field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='review', to='bookings.booking')),
        migrations.AddField(model_name='shopreview', name='customer_name', field=models.CharField(default='', max_length=120), preserve_default=False),
    ]
