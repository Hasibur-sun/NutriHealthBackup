from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    path("", include("tracker.urls")),
]

# Show uploaded recipe photos while we develop on our own computer. The other uploaded
# files are private, so they only open through views that check who is asking.
urlpatterns += static(settings.MEDIA_URL + "recipes/", document_root=settings.MEDIA_ROOT / "recipes")
