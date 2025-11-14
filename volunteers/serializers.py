from rest_framework import serializers
from .models import Volunteer

class VolunteerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Volunteer
        fields = [
            'id', 'email', 'first_name', 'last_name', 'phone', 'address',
            'date_of_birth', 'gender', 'skills', 'availability',
            'emergency_contact', 'emergency_phone', 'is_approved',
            'approved_by', 'approved_at', 'hubspot_id', 'synced_to_hubspot',
            'last_synced', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'approved_by', 'approved_at', 'hubspot_id', 'synced_to_hubspot', 'last_synced', 'created_at', 'updated_at']