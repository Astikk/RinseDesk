from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('bookings', '0010_one_review_per_browser')]

    operations = [
        migrations.CreateModel(
            name='WalkInSale',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('customer_name', models.CharField(blank=True, max_length=120)),
                ('vehicle_plate', models.CharField(blank=True, max_length=20)),
                ('amount_minor', models.PositiveIntegerField(help_text='Amount in the smallest currency unit.')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('shop', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='walk_in_sales', to='bookings.shop')),
            ],
            options={'ordering': ['-created_at', '-id']},
        ),
        migrations.AddIndex(
            model_name='walkinsale',
            index=models.Index(fields=['shop', '-created_at'], name='walkin_shop_created_idx'),
        ),
    ]
