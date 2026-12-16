from django.contrib.auth import views as auth_views
from django.urls import path

from ventanilla import views

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='ventanilla/login.html',
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('radicar/', views.radicar, name='radicar'),
    path('constancia/<str:numero_radicado>/', views.constancia, name='constancia'),
    path('tablero/', views.tablero, name='tablero'),
    path('expediente/<str:numero_radicado>/', views.expediente, name='expediente'),
    path('health/', views.health, name='health'),
]
