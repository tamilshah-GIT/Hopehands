from django.utils import timezone
from django.contrib import admin
from .models import Volunteer

@admin.register(Volunteer)
class VolunteerAdmin(admin.ModelAdmin):
    list_display = ['first_name', 'last_name', 'email', 'is_approved', 'synced_to_hubspot', 'created_at']
    list_filter = ['is_approved', 'synced_to_hubspot', 'created_at']
    search_fields = ['first_name', 'last_name', 'email']
    readonly_fields = ['hubspot_id', 'synced_to_hubspot', 'last_synced', 'created_at', 'updated_at']

    actions = ['approve_volunteers', 'sync_to_hubspot']

    def approve_volunteers(self, request, queryset):
        for volunteer in queryset:
            if not volunteer.is_approved:
                volunteer.is_approved = True
                volunteer.approved_by = request.user
                volunteer.approved_at = timezone.now()
                volunteer.save()
        self.message_user(request, f'Approved {queryset.count()} volunteers.')
    approve_volunteers.short_description = 'Approve selected volunteers'

    def sync_to_hubspot(self, request, queryset):
        from .views import create_hubspot_contact
        synced_count = 0
        for volunteer in queryset:
            print(f"Syncing volunteer: {volunteer.email}")  # Debug logging
            hubspot_id = create_hubspot_contact(volunteer)
            if hubspot_id:
                volunteer.hubspot_id = hubspot_id
                volunteer.synced_to_hubspot = True
                volunteer.last_synced = timezone.now()
                volunteer.save()
                synced_count += 1
                print(f"Successfully synced {volunteer.email} to HubSpot with ID: {hubspot_id}")  # Debug logging
            else:
                print(f"Failed to sync {volunteer.email} to HubSpot")  # Debug logging
        self.message_user(request, f'Synced {synced_count} volunteers to HubSpot.')
    sync_to_hubspot.short_description = 'Sync selected volunteers to HubSpot'
