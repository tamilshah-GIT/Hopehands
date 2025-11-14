from django.db import models
from django.contrib.auth.models import User

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    # Add any additional user profile fields here if needed

    def __str__(self):
        return self.user.username

class Volunteer(models.Model):
    # HubSpot core fields
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100, default='')
    last_name = models.CharField(max_length=100, default='')
    phone = models.CharField(max_length=20, blank=True, default='')
    address = models.TextField(blank=True, default='')

    # Additional fields for Django app
    date_of_birth = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=10, blank=True, default='')
    skills = models.TextField(blank=True, default='')
    availability = models.TextField(blank=True, default='')
    emergency_contact = models.CharField(max_length=100, blank=True, default='')
    emergency_phone = models.CharField(max_length=20, blank=True, default='')

    # Approval status
    is_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    # HubSpot sync fields
    hubspot_id = models.CharField(max_length=100, blank=True, null=True)
    synced_to_hubspot = models.BooleanField(default=False)
    last_synced = models.DateTimeField(null=True, blank=True)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.email}"

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['is_approved']),
            models.Index(fields=['created_at']),
            models.Index(fields=['synced_to_hubspot']),
        ]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def is_synced_recently(self):
        """Check if volunteer was synced to HubSpot in the last 24 hours"""
        if not self.last_synced:
            return False
        from django.utils import timezone
        return (timezone.now() - self.last_synced).days < 1
