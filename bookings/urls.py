from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('for-shops/sign-up/', views.register_shop, name='register_shop'),
    path('account/sign-up/', views.register_customer, name='register_customer'),
    path('account/bookings/', views.customer_booking_history, name='customer_booking_history'),
    path('bookings/manage/', views.manage_booking_page, name='manage_booking_page'),
    path('shop/<slug:slug>/', views.shop_page, name='shop_page'),
    path('owner/', views.owner_dashboard, name='owner_dashboard'),
    path('owner/shop-qr.svg', views.shop_qr_code, name='shop_qr_code'),
    path('platform/', views.platform_dashboard, name='platform_dashboard'),
    path('api/shops/', views.PublicShopListAPI.as_view(), name='api_shops'),
    path('api/shops/<slug:slug>/', views.PublicShopAPI.as_view(), name='api_shop'),
    path('api/shops/<slug:slug>/reviews/', views.ShopReviewsAPI.as_view(), name='api_shop_reviews'),
    path('api/shops/<slug:slug>/availability/', views.AvailabilityAPI.as_view(), name='api_availability'),
    path('api/bookings/', views.CreateBookingAPI.as_view(), name='api_create_booking'),
    path('api/bookings/manage/', views.ManageBookingAPI.as_view(), name='api_manage_booking'),
    path('api/owner/shop/', views.OwnerShopAPI.as_view(), name='api_owner_shop'),
    path('api/owner/shop/photos/<int:photo_id>/', views.OwnerShopPhotoDetailAPI.as_view(), name='api_owner_shop_photo'),
    path('api/owner/bookings/', views.OwnerBookingsAPI.as_view(), name='api_owner_bookings'),
    path('api/owner/records/', views.OwnerRecordsAPI.as_view(), name='api_owner_records'),
    path('api/owner/walk-ins/', views.OwnerWalkInSalesAPI.as_view(), name='api_owner_walk_ins'),
    path('api/owner/walk-ins/<int:sale_id>/', views.OwnerWalkInSaleDetailAPI.as_view(), name='api_owner_walk_in'),
    path('api/owner/bookings/<int:booking_id>/', views.OwnerBookingStatusAPI.as_view(), name='api_owner_booking'),
    path('api/owner/services/', views.OwnerServicesAPI.as_view(), name='api_owner_services'),
    path('api/owner/services/<int:service_id>/', views.OwnerServiceDetailAPI.as_view(), name='api_owner_service'),
    path('api/owner/bays/', views.OwnerBaysAPI.as_view(), name='api_owner_bays'),
    path('api/owner/bays/<int:bay_id>/', views.OwnerBayDetailAPI.as_view(), name='api_owner_bay'),
]
