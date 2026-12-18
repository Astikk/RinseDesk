import django.core.validators
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('bookings', '0004_shop_brand_images')]
    operations = [migrations.CreateModel(name='ShopPhoto', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('image', models.FileField(upload_to='shops/photos/', validators=[django.core.validators.FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])])),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('shop', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='photos', to='bookings.shop')),
    ], options={'ordering': ['created_at', 'id']})]
