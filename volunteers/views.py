import csv
import io
from datetime import datetime
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q, Count, Prefetch
from django.core.paginator import Paginator
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.pagination import PageNumberPagination
import requests

from .models import Volunteer
from .forms import VolunteerForm, CSVUploadForm
from .serializers import VolunteerSerializer

# HubSpot API helper functions
def create_hubspot_contact(volunteer):
    """Create a contact in HubSpot"""
    url = f"{settings.HUBSPOT_API_URL}/crm/v3/objects/contacts"
    headers = {
        'Authorization': f'Bearer {settings.HUBSPOT_ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }

    # Build properties dictionary with only HubSpot's default contact properties
    properties = {
        "email": volunteer.email,
        "firstname": volunteer.first_name,
        "lastname": volunteer.last_name,
    }

    # Add standard HubSpot contact properties only if they have values
    if volunteer.phone:
        properties["phone"] = volunteer.phone
    if volunteer.address:
        properties["address"] = volunteer.address
    if volunteer.date_of_birth:
        properties["date_of_birth"] = volunteer.date_of_birth.strftime('%Y-%m-%d')

    # Use standard HubSpot properties only
    if volunteer.phone:
        properties["phone"] = volunteer.phone
    if volunteer.address:
        properties["address"] = volunteer.address
    if volunteer.date_of_birth:
        properties["date_of_birth"] = volunteer.date_of_birth.strftime('%Y-%m-%d')

    data = {"properties": properties}

    print(f"Sending data to HubSpot: {data}")  # Debug logging

    try:
        response = requests.post(url, json=data, headers=headers)
        print(f"HubSpot response status: {response.status_code}")  # Debug logging
        print(f"HubSpot response: {response.text}")  # Debug logging

        if response.status_code == 201:
            return response.json()['id']
        else:
            print(f"HubSpot API error: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"Error creating HubSpot contact: {e}")
        return None

def update_hubspot_contact(hubspot_id, volunteer):
    """Update a contact in HubSpot"""
    url = f"{settings.HUBSPOT_API_URL}/crm/v3/objects/contacts/{hubspot_id}"
    headers = {
        'Authorization': f'Bearer {settings.HUBSPOT_ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }
    data = {
        "properties": {
            "email": volunteer.email,
            "firstname": volunteer.first_name,
            "lastname": volunteer.last_name,
            "phone": volunteer.phone,
            "address": volunteer.address,
            "date_of_birth": volunteer.date_of_birth.strftime('%Y-%m-%d') if volunteer.date_of_birth else None,
            "gender": volunteer.gender,
            "skills": volunteer.skills,
            "availability": volunteer.availability,
            "emergency_contact": volunteer.emergency_contact,
            "emergency_phone": volunteer.emergency_phone,
        }
    }
    try:
        response = requests.patch(url, json=data, headers=headers)
        return response.status_code == 200
    except Exception as e:
        print(f"Error updating HubSpot contact: {e}")
        return False

def delete_hubspot_contact(hubspot_id):
    """Delete a contact from HubSpot"""
    url = f"{settings.HUBSPOT_API_URL}/crm/v3/objects/contacts/{hubspot_id}"
    headers = {
        'Authorization': f'Bearer {settings.HUBSPOT_ACCESS_TOKEN}',
    }
    try:
        response = requests.delete(url, headers=headers)
        return response.status_code == 204
    except Exception as e:
        print(f"Error deleting HubSpot contact: {e}")
        return False

def get_hubspot_contact(hubspot_id=None, email=None):
    """Get contact from HubSpot by ID or email"""
    if hubspot_id:
        url = f"{settings.HUBSPOT_API_URL}/crm/v3/objects/contacts/{hubspot_id}"
    elif email:
        url = f"{settings.HUBSPOT_API_URL}/crm/v3/objects/contacts/search"
    else:
        return None

    headers = {
        'Authorization': f'Bearer {settings.HUBSPOT_ACCESS_TOKEN}',
    }

    if email:
        data = {
            "filterGroups": [{
                "filters": [{
                    "propertyName": "email",
                    "operator": "EQ",
                    "value": email
                }]
            }]
        }
        try:
            response = requests.post(url, json=data, headers=headers)
            if response.status_code == 200:
                results = response.json().get('results', [])
                return results[0] if results else None
        except Exception as e:
            print(f"Error getting HubSpot contact: {e}")
            return None
    else:
        try:
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            print(f"Error getting HubSpot contact: {e}")
            return None

# Optimization utilities
def get_cached_volunteer_count():
    """Get cached volunteer count to avoid repeated database queries"""
    cache_key = 'volunteer_count'
    count = cache.get(cache_key)
    if count is None:
        count = Volunteer.objects.count()
        cache.set(cache_key, count, timeout=300)  # Cache for 5 minutes
    return count

def get_volunteers_with_prefetch(page=1, per_page=20, search_query=None):
    """Optimized volunteer queryset with prefetch and pagination"""
    queryset = Volunteer.objects.select_related('approved_by').only(
        'id', 'email', 'first_name', 'last_name', 'phone', 'is_approved',
        'synced_to_hubspot', 'created_at', 'approved_by__username'
    )

    if search_query:
        queryset = queryset.filter(
            Q(email__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(skills__icontains=search_query)
        )

    paginator = Paginator(queryset, per_page)
    return paginator.get_page(page)

# Web Views
def home(request):
    """Home view with cached statistics"""
    context = {
        'total_volunteers': get_cached_volunteer_count(),
        'approved_volunteers': cache.get_or_set(
            'approved_volunteer_count',
            lambda: Volunteer.objects.filter(is_approved=True).count(),
            timeout=300
        ),
        'recent_volunteers': cache.get_or_set(
            'recent_volunteers',
            lambda: list(Volunteer.objects.filter(
                created_at__gte=timezone.now() - timezone.timedelta(days=7)
            ).values('first_name', 'last_name', 'created_at')[:5]),
            timeout=3600
        ),
    }
    return render(request, 'volunteers/home.html', context)

def create_volunteer(request):
    if request.method == 'POST':
        form = VolunteerForm(request.POST)
        if form.is_valid():
            volunteer = Volunteer(
                email=form.cleaned_data['email'],
                first_name=form.cleaned_data['first_name'],
                last_name=form.cleaned_data['last_name'],
                phone=form.cleaned_data.get('phone', ''),
                address=form.cleaned_data.get('address', ''),
                date_of_birth=form.cleaned_data.get('date_of_birth'),
                gender=form.cleaned_data.get('gender', ''),
                skills=form.cleaned_data.get('skills', ''),
                availability=form.cleaned_data.get('availability', ''),
                emergency_contact=form.cleaned_data.get('emergency_contact', ''),
                emergency_phone=form.cleaned_data.get('emergency_phone', ''),
            )
            volunteer.save()

            # Immediately sync to HubSpot upon creation
            print(f"Creating volunteer: {volunteer.email}")  # Debug logging
            hubspot_id = create_hubspot_contact(volunteer)
            if hubspot_id:
                volunteer.hubspot_id = hubspot_id
                volunteer.synced_to_hubspot = True
                volunteer.last_synced = timezone.now()
                volunteer.save()
                messages.success(request, f'Volunteer created successfully and synced to HubSpot. HubSpot ID: {hubspot_id}')
                print(f"Successfully synced to HubSpot with ID: {hubspot_id}")  # Debug logging
            else:
                messages.warning(request, 'Volunteer created but failed to sync to HubSpot. Check console for details.')
                print(f"Failed to sync {volunteer.email} to HubSpot")  # Debug logging

            return redirect('view_volunteers')
        else:
            # Form validation failed - show errors
            messages.error(request, 'Please correct the errors below.')
    else:
        form = VolunteerForm()
    return render(request, 'volunteers/create_volunteer.html', {'form': form})

@login_required
def view_volunteers(request):
    """Optimized view volunteers with pagination and caching"""
    page = request.GET.get('page', '1')
    search_query = request.GET.get('search', '').strip()
    per_page = 20

    # Use optimized function for better performance
    volunteers_page = get_volunteers_with_prefetch(
        page=int(page) if isinstance(page, str) and page.isdigit() else 1,
        per_page=per_page,
        search_query=search_query if search_query else None
    )

    context = {
        'volunteers': volunteers_page,
        'search_query': search_query,
        'total_count': volunteers_page.paginator.count,
        'stats': {
            'approved': cache.get_or_set(
                'approved_count',
                lambda: Volunteer.objects.filter(is_approved=True).count(),
                timeout=600
            ),
            'synced': cache.get_or_set(
                'synced_count',
                lambda: Volunteer.objects.filter(synced_to_hubspot=True).count(),
                timeout=600
            ),
        }
    }
    return render(request, 'volunteers/view_volunteers.html', context)

@login_required
def volunteer_detail(request, pk):
    """Optimized volunteer detail view with select_related"""
    cache_key = f'volunteer_detail_{pk}'
    volunteer = cache.get(cache_key)

    if volunteer is None:
        volunteer = get_object_or_404(
            Volunteer.objects.select_related('approved_by'),
            pk=pk
        )
        # Cache for 10 minutes since detail data changes less frequently
        cache.set(cache_key, volunteer, timeout=600)

    return render(request, 'volunteers/volunteer_detail.html', {'volunteer': volunteer})

@login_required
def update_volunteer(request, pk):
    volunteer = get_object_or_404(Volunteer, pk=pk)
    if request.method == 'POST':
        form = VolunteerForm(request.POST, instance=volunteer)
        if form.is_valid():
            form.save()
            messages.success(request, 'Volunteer updated successfully.')
            return redirect('volunteer_detail', pk=pk)
    else:
        form = VolunteerForm(instance=volunteer)
    return render(request, 'volunteers/update_volunteer.html', {'form': form, 'volunteer': volunteer})

@login_required
def delete_volunteer(request, pk):
    volunteer = get_object_or_404(Volunteer, pk=pk)
    if request.method == 'POST':
        # Delete from HubSpot if synced
        if volunteer.hubspot_id:
            delete_hubspot_contact(volunteer.hubspot_id)
        volunteer.delete()
        messages.success(request, 'Volunteer deleted successfully.')
        return redirect('view_volunteers')
    return render(request, 'volunteers/delete_confirm.html', {'volunteer': volunteer})

@login_required
@user_passes_test(lambda u: u.is_staff)
def approve_volunteer(request, pk):
    volunteer = get_object_or_404(Volunteer, pk=pk)
    if not volunteer.is_approved:
        volunteer.is_approved = True
        volunteer.approved_by = request.user
        volunteer.approved_at = timezone.now()

        # Sync to HubSpot
        print(f"Approving volunteer: {volunteer.email}")  # Debug logging
        hubspot_id = create_hubspot_contact(volunteer)
        if hubspot_id:
            volunteer.hubspot_id = hubspot_id
            volunteer.synced_to_hubspot = True
            volunteer.last_synced = timezone.now()
            messages.success(request, f'Volunteer approved and synced to HubSpot. HubSpot ID: {hubspot_id}')
            print(f"Successfully synced to HubSpot with ID: {hubspot_id}")  # Debug logging
        else:
            messages.warning(request, 'Volunteer approved but failed to sync to HubSpot. Check console for details.')
            print(f"Failed to sync {volunteer.email} to HubSpot")  # Debug logging

        volunteer.save()

    return redirect('view_volunteers')

def upload_csv(request):
    if request.method == 'POST':
        form = CSVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = request.FILES['csv_file']
            decoded_file = csv_file.read().decode('utf-8')
            io_string = io.StringIO(decoded_file)
            reader = csv.DictReader(io_string)

            success_count = 0
            error_count = 0

            # Create a mapping for different possible header formats
            header_mapping = {
                'email': ['email', 'email (required)'],
                'first_name': ['first_name', 'firstname', 'first_name (required)'],
                'last_name': ['last_name', 'lastname', 'last_name (required)'],
                'phone': ['phone'],
                'address': ['address'],
                'date_of_birth': ['date_of_birth', 'date_of_birth (yyyy-mm-dd)', 'date_of_birth (yyyy/mm/dd)', 'date_of_birth (mm/dd/yyyy)', 'date_of_birth (yyyy-mm-dd)', 'date_of_birth (YYYY-MM-DD)'],
                'gender': ['gender'],
                'skills': ['skills'],
                'availability': ['availability'],
                'emergency_contact': ['emergency_contact'],
                'emergency_phone': ['emergency_phone']
            }

            for row_num, row in enumerate(reader, start=2):  # Start at 2 since row 1 is header
                try:
                    # Debug: print what we got from the CSV
                    print(f"Processing row {row_num}: {row}")

                    # Function to find value by trying different header variations
                    def get_value(field_name):
                        for possible_header in header_mapping[field_name]:
                            if possible_header in row and row[possible_header]:
                                return row[possible_header].strip()
                        return ''

                    # Validate required fields
                    email = get_value('email')
                    first_name = get_value('first_name')
                    last_name = get_value('last_name')

                    if not email or not first_name or not last_name:
                        error_count += 1
                        print(f"Error importing row {row_num}: Missing required fields - email: '{email}', first_name: '{first_name}', last_name: '{last_name}'")
                        continue

                    # Validate email format
                    if '@' not in email or '.' not in email.split('@')[1]:
                        error_count += 1
                        print(f"Error importing row {row_num}: Invalid email format - '{email}'")
                        continue

                    # Check for duplicate email
                    if Volunteer.objects.filter(email=email).exists():
                        error_count += 1
                        print(f"Error importing row {row_num}: Duplicate email - '{email}'")
                        continue

                    volunteer = Volunteer(
                        email=email,
                        first_name=first_name,
                        last_name=last_name,
                        phone=row.get('phone', '').strip(),
                        address=row.get('address', '').strip(),
                        gender=row.get('gender', '').strip(),
                        skills=row.get('skills', '').strip(),
                        availability=row.get('availability', '').strip(),
                        emergency_contact=row.get('emergency_contact', '').strip(),
                        emergency_phone=row.get('emergency_phone', '').strip(),
                    )

                    # Handle date_of_birth if provided
                    date_of_birth = row.get('date_of_birth', '').strip()
                    if date_of_birth:
                        try:
                            from datetime import datetime
                            volunteer.date_of_birth = datetime.strptime(date_of_birth, '%Y-%m-%d').date()
                        except ValueError:
                            print(f"Warning: Invalid date format for {email}: '{date_of_birth}' - skipping date field")

                    volunteer.save()

                    # Sync to HubSpot immediately
                    print(f"Importing volunteer: {volunteer.email}")  # Debug logging
                    hubspot_id = create_hubspot_contact(volunteer)
                    if hubspot_id:
                        volunteer.hubspot_id = hubspot_id
                        volunteer.synced_to_hubspot = True
                        volunteer.last_synced = timezone.now()
                        volunteer.save()
                        print(f"Successfully synced imported volunteer to HubSpot with ID: {hubspot_id}")  # Debug logging
                    else:
                        print(f"Failed to sync imported volunteer {volunteer.email} to HubSpot")  # Debug logging

                    success_count += 1
                except Exception as e:
                    error_count += 1
                    print(f"Error importing row: {e}")

            messages.success(request, f'Successfully imported {success_count} volunteers. {error_count} errors.')
            return redirect('view_volunteers')
    else:
        form = CSVUploadForm()
    return render(request, 'volunteers/upload_csv.html', {'form': form})

@login_required
@user_passes_test(lambda u: u.is_staff)
def view_contact_hubspot(request, identifier):
    """View contact information from HubSpot"""
    contact = None
    error = None

    # Try to find by ID first, then by email
    try:
        contact = get_hubspot_contact(hubspot_id=identifier)
        if not contact:
            contact = get_hubspot_contact(email=identifier)
    except Exception as e:
        error = str(e)

    if contact:
        return render(request, 'volunteers/hubspot_contact_detail.html', {'contact': contact})
    else:
        return render(request, 'volunteers/hubspot_contact_detail.html', {'error': error or 'Contact not found'})

# API Views
class VolunteerViewSet(viewsets.ModelViewSet):
    queryset = Volunteer.objects.all()
    serializer_class = VolunteerSerializer
    permission_classes = [IsAuthenticated]

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_volunteer_api(request, pk):
    try:
        volunteer = Volunteer.objects.get(pk=pk)
        if not volunteer.is_approved:
            volunteer.is_approved = True
            volunteer.approved_by = request.user
            volunteer.approved_at = timezone.now()

            # Sync to HubSpot
            hubspot_id = create_hubspot_contact(volunteer)
            if hubspot_id:
                volunteer.hubspot_id = hubspot_id
                volunteer.synced_to_hubspot = True
                volunteer.last_synced = timezone.now()

            volunteer.save()
            return Response({'message': 'Volunteer approved and synced to HubSpot'}, status=status.HTTP_200_OK)
        else:
            return Response({'message': 'Volunteer already approved'}, status=status.HTTP_400_BAD_REQUEST)
    except Volunteer.DoesNotExist:
        return Response({'error': 'Volunteer not found'}, status=status.HTTP_404_NOT_FOUND)

@login_required
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def hubspot_contact_api(request):
    """Get contact from HubSpot by ID or email with caching"""
    contact_id = request.GET.get('id')
    email = request.GET.get('email')

    if not contact_id and not email:
        return Response({'error': 'Provide either id or email parameter'}, status=status.HTTP_400_BAD_REQUEST)

    # Create cache key
    cache_key = f'hubspot_contact_{contact_id or email}'

    # Try to get from cache first
    contact = cache.get(cache_key)
    if contact is None:
        contact = get_hubspot_contact(hubspot_id=contact_id, email=email)
        # Cache successful responses for 30 minutes
        if contact:
            cache.set(cache_key, contact, timeout=1800)

    if contact:
        return Response(contact)
    else:
        return Response({'error': 'Contact not found'}, status=status.HTTP_404_NOT_FOUND)


class OptimizedPagination(PageNumberPagination):
    """Custom pagination with optimized page size"""
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class OptimizedThrottle(UserRateThrottle):
    """Custom throttle for API optimization"""
    rate = '1000/hour'


class VolunteerViewSet(viewsets.ModelViewSet):
    queryset = Volunteer.objects.all()
    serializer_class = VolunteerSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptimizedPagination
    throttle_classes = [OptimizedThrottle]

    def get_queryset(self):
        """Optimized queryset with select_related and filtering"""
        queryset = Volunteer.objects.select_related('approved_by').only(
            'id', 'email', 'first_name', 'last_name', 'phone', 'is_approved',
            'synced_to_hubspot', 'created_at', 'approved_by__username'
        )

        # Apply filters
        search = self.request.query_params.get('search', '')
        if search:
            queryset = queryset.filter(
                Q(email__icontains=search) |
                Q(first_name__icontains=search) |
                Q(last_name__icontains=search) |
                Q(skills__icontains=search)
            )

        approved = self.request.query_params.get('approved')
        if approved is not None:
            queryset = queryset.filter(is_approved=approved.lower() == 'true')

        synced = self.request.query_params.get('synced')
        if synced is not None:
            queryset = queryset.filter(synced_to_hubspot=synced.lower() == 'true')

        return queryset
