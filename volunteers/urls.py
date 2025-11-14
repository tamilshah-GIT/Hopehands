from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'api/volunteers', views.VolunteerViewSet)

urlpatterns = [
    path('', views.home, name='home'),
    path('create/', views.create_volunteer, name='create_volunteer'),
    path('view/', views.view_volunteers, name='view_volunteers'),
    path('volunteer/<int:pk>/', views.volunteer_detail, name='volunteer_detail'),
    path('volunteer/<int:pk>/update/', views.update_volunteer, name='update_volunteer'),
    path('volunteer/<int:pk>/delete/', views.delete_volunteer, name='delete_volunteer'),
    path('volunteer/<int:pk>/approve/', views.approve_volunteer, name='approve_volunteer'),
    path('upload-csv/', views.upload_csv, name='upload_csv'),
    path('hubspot-contact/<str:identifier>/', views.view_contact_hubspot, name='view_contact_hubspot'),

    # API URLs
    path('api/approve/<int:pk>/', views.approve_volunteer_api, name='approve_volunteer_api'),
    path('api/hubspot-contact/', views.hubspot_contact_api, name='hubspot_contact_api'),
]

urlpatterns += router.urls