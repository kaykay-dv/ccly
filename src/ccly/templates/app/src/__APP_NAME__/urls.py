from django.urls import path

from .views import HealthView

urlpatterns = [
    path("__APP_NAME__/health/", HealthView.as_view(), name="health"),
]
