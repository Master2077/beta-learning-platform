"""
Маршруты URL проекта config.

Список urlpatterns связывает адреса с обработчиками.
Документация: https://docs.djangoproject.com/en/6.1/topics/http/urls/

Примеры:
Обработчики-функции:
    1. Импорт: from my_app import views
    2. Маршрут: path('', views.home, name='home')
Обработчики-классы:
    1. Импорт: from other_app.views import Home
    2. Маршрут: path('', Home.as_view(), name='home')
Подключение других маршрутов:
    1. Импорт: from django.urls import include, path
    2. Маршрут: path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from .swagger import schema_view

urlpatterns = [
    path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='swagger'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='redoc'),
    path('swagger.json', schema_view.without_ui(cache_timeout=0), {'format': 'json'}, name='schema-json'),
    path('admin/', admin.site.urls),
    path('api/', include('materials.urls')),
    path('api/', include('users.urls')),
]
