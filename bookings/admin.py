from django.contrib import admin
from django.utils import timezone
from datetime import timedelta

from .models import Booking, Shop, ShopPhoto, ShopReview, WalkInSale, WashBay, WashService


class BayInline(admin.TabularInline):
    model = WashBay
    extra = 0


class ServiceInline(admin.TabularInline):
    model = WashService
    extra = 0


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'is_open', 'plan_status', 'access_state', 'plan_expires_at')
    list_filter = ('is_open', 'plan_status')
    search_fields = ('name', 'slug', 'owner__email')
    readonly_fields = ('created_at', 'plan_expires_at')
    fields = ('owner', 'name', 'slug', 'address', 'phone', 'timezone_name', 'open_days',
              'opens_at', 'closes_at', 'interval_minutes', 'advance_booking_days',
              'currency', 'is_open', 'closed_message', 'plan_status', 'plan_expires_at',
              'created_at')
    inlines = [BayInline, ServiceInline]
    actions = ('renew_annual_plan', 'suspend_plan', 'restore_suspended_access')

    @admin.display(description='Access')
    def access_state(self, obj):
        return 'Active' if obj.license_active else 'Expired' if obj.plan_status in {Shop.PlanStatus.TRIAL, Shop.PlanStatus.ACTIVE} else 'Access blocked'

    @admin.action(description='Activate or renew annual plan for one year')
    def renew_annual_plan(self, request, queryset):
        now = timezone.now()
        for shop in queryset:
            shop.plan_status = Shop.PlanStatus.ACTIVE
            shop.plan_expires_at = max(shop.plan_expires_at, now) + timedelta(days=365)
            shop.save(update_fields=('plan_status', 'plan_expires_at'))

    @admin.action(description='Restore suspended access, keeping current expiry')
    def restore_suspended_access(self, request, queryset):
        queryset.filter(plan_status=Shop.PlanStatus.SUSPENDED).update(plan_status=Shop.PlanStatus.ACTIVE)

    @admin.action(description='Suspend selected shop plans')
    def suspend_plan(self, request, queryset):
        queryset.update(plan_status=Shop.PlanStatus.SUSPENDED)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('reference', 'shop', 'customer_name', 'service', 'bay', 'starts_at', 'status')
    list_filter = ('status', 'shop')
    search_fields = ('customer_name', 'customer_email', 'customer_phone', 'reference')
    readonly_fields = ('reference', 'created_at')


@admin.register(WashBay)
class WashBayAdmin(admin.ModelAdmin):
    list_display = ('name', 'shop', 'is_active')
    list_filter = ('is_active', 'shop')


@admin.register(WashService)
class WashServiceAdmin(admin.ModelAdmin):
    list_display = ('name', 'shop', 'duration_minutes', 'price_minor', 'is_active')
    list_filter = ('is_active', 'shop')


@admin.register(ShopReview)
class ShopReviewAdmin(admin.ModelAdmin):
    list_display = ('shop', 'customer_name', 'rating', 'comment_preview', 'created_at', 'updated_at')
    list_filter = ('shop', 'rating', 'created_at')
    search_fields = ('shop__name', 'customer_name', 'comment')
    readonly_fields = ('created_at', 'updated_at', 'reviewer_key')
    ordering = ('-updated_at',)

    @admin.display(description='Comment')
    def comment_preview(self, obj):
        return obj.comment[:80] + ('…' if len(obj.comment) > 80 else '')


@admin.register(WalkInSale)
class WalkInSaleAdmin(admin.ModelAdmin):
    list_display = ('shop', 'customer_name', 'vehicle_plate', 'amount_minor', 'created_at')
    list_filter = ('shop', 'created_at')
    search_fields = ('shop__name', 'customer_name', 'vehicle_plate')
    readonly_fields = ('created_at',)


@admin.register(ShopPhoto)
class ShopPhotoAdmin(admin.ModelAdmin):
    list_display = ('shop', 'image', 'created_at')
    list_filter = ('shop', 'created_at')
    search_fields = ('shop__name',)
    readonly_fields = ('created_at',)
