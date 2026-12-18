from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('bookings', '0005_shopphoto')]
    operations = [migrations.CreateModel(name='ShopReview', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('rating', models.PositiveSmallIntegerField()),
        ('comment', models.CharField(blank=True, max_length=800)),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('booking', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='review', to='bookings.booking')),
    ], options={'ordering': ['-created_at']})]
