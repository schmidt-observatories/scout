from django.urls import path

from core import views

urlpatterns = [
    path("", views.home),
    path("explore", views.explore),
    path("about", views.about),
    path("connections", views.connections),
    path("api/graph", views.graph),
    path("api/clusters", views.clusters),
    path("api/clusters/<int:pk>", views.cluster_detail),
    path("api/map", views.topic_map),
    path("api/search", views.search),
]
