from django.urls import path
from . import views

urlpatterns = [
    path('', views.landing_page, name='landing_page'),
    path('auth/', views.auth_view, name='auth_view'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('product/<str:product_id>/', views.product_detail_view, name='product_detail'),
    path('profile/', views.profile_view, name='profile'),
    path('cart/add/<str:product_id>/', views.cart_add, name='cart_add'),
    path('cart/update/<str:product_id>/', views.cart_update, name='cart_update'),
    path('cart/remove/<str:product_id>/', views.cart_remove, name='cart_remove'),
    path('cart/checkout/', views.cart_checkout, name='cart_checkout'),
    path('api/chat/', views.api_chat, name='api_chat'),
    path('api/chat/clear/', views.api_chat_clear, name='api_chat_clear'),
    path('api/search/', views.api_search, name='api_search'),
]
