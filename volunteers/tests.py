import io
import csv
from datetime import date
from django.test import TestCase, Client, RequestFactory
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest.mock import patch, MagicMock
from .models import Volunteer
from .forms import VolunteerForm, CSVUploadForm
from .views import (
    home, create_volunteer, view_volunteers, volunteer_detail, update_volunteer,
    delete_volunteer, upload_csv, view_contact_hubspot, approve_volunteer,
    VolunteerViewSet, approve_volunteer_api, hubspot_contact_api
)


class VolunteerViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.factory = RequestFactory()
        self.user = User.objects.create_user(username='testuser', password='password')
        self.staff_user = User.objects.create_user(username='staffuser', password='password', is_staff=True)

        # Create test volunteer
        self.volunteer = Volunteer.objects.create(
            email='test@example.com',
            first_name='John',
            last_name='Doe',
            phone='1234567890',
            address='123 Main St',
            date_of_birth=date(1990, 1, 1),
            gender='Male',
            skills='Python, Django',
            availability='Weekends'
        )

    # Home View Tests
    def test_home_view(self):
        """Test home view renders correctly"""
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/home.html')

    # Create Volunteer View Tests
    def test_create_volunteer_get(self):
        """Test create volunteer GET request"""
        response = self.client.get(reverse('create_volunteer'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/create_volunteer.html')
        self.assertIsInstance(response.context['form'], VolunteerForm)

    @patch('volunteers.views.create_hubspot_contact')
    def test_create_volunteer_post_valid(self, mock_hubspot):
        """Test create volunteer POST with valid data"""
        mock_hubspot.return_value = 'hubspot_id_123'

        data = {
            'email': 'newvolunteer@example.com',
            'first_name': 'Jane',
            'last_name': 'Smith',
            'phone': '0987654321',
            'address': '456 Oak St',
            'gender': 'Female',
            'skills': 'JavaScript, React',
            'availability': 'Evenings'
        }

        response = self.client.post(reverse('create_volunteer'), data)
        self.assertRedirects(response, reverse('view_volunteers'))

        volunteer = Volunteer.objects.get(email='newvolunteer@example.com')
        self.assertEqual(volunteer.first_name, 'Jane')
        self.assertTrue(volunteer.synced_to_hubspot)
        self.assertEqual(volunteer.hubspot_id, 'hubspot_id_123')

    @patch('volunteers.views.create_hubspot_contact')
    def test_create_volunteer_post_invalid(self, mock_hubspot):
        """Test create volunteer POST with invalid data"""
        mock_hubspot.return_value = None

        data = {
            'email': '',  # Invalid email
            'first_name': 'Jane',
            'last_name': 'Smith'
        }

        response = self.client.post(reverse('create_volunteer'), data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/create_volunteer.html')
        self.assertFalse(response.context['form'].is_valid())

    # View Volunteers Tests
    def test_view_volunteers_unauthenticated(self):
        """Test view volunteers requires authentication"""
        response = self.client.get(reverse('view_volunteers'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('view_volunteers')}")

    def test_view_volunteers_authenticated(self):
        """Test view volunteers renders correctly for authenticated user"""
        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('view_volunteers'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/view_volunteers.html')
        self.assertIn('volunteers', response.context)

    # Volunteer Detail Tests
    def test_volunteer_detail_unauthenticated(self):
        """Test volunteer detail requires authentication"""
        response = self.client.get(reverse('volunteer_detail', args=[self.volunteer.pk]))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('volunteer_detail', args=[self.volunteer.pk])}")

    def test_volunteer_detail_authenticated(self):
        """Test volunteer detail renders correctly"""
        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('volunteer_detail', args=[self.volunteer.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/volunteer_detail.html')
        self.assertEqual(response.context['volunteer'], self.volunteer)

    def test_volunteer_detail_not_found(self):
        """Test volunteer detail with invalid ID"""
        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('volunteer_detail', args=[999]))
        self.assertEqual(response.status_code, 404)

    # Update Volunteer Tests
    def test_update_volunteer_unauthenticated(self):
        """Test update volunteer requires authentication"""
        response = self.client.get(reverse('update_volunteer', args=[self.volunteer.pk]))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('update_volunteer', args=[self.volunteer.pk])}")

    def test_update_volunteer_get(self):
        """Test update volunteer GET request"""
        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('update_volunteer', args=[self.volunteer.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/update_volunteer.html')
        self.assertIsInstance(response.context['form'], VolunteerForm)

    def test_update_volunteer_post_valid(self):
        """Test update volunteer POST with valid data"""
        self.client.login(username='testuser', password='password')

        data = {
            'email': 'updated@example.com',
            'first_name': 'John',
            'last_name': 'Updated',
            'phone': '1234567890',
            'address': '123 Main St',
            'gender': 'Male',
            'skills': 'Updated Skills',
            'availability': 'Updated Availability'
        }

        response = self.client.post(reverse('update_volunteer', args=[self.volunteer.pk]), data)
        self.assertRedirects(response, reverse('volunteer_detail', args=[self.volunteer.pk]))

        self.volunteer.refresh_from_db()
        self.assertEqual(self.volunteer.email, 'updated@example.com')
        self.assertEqual(self.volunteer.last_name, 'Updated')

    def test_update_volunteer_post_invalid(self):
        """Test update volunteer POST with invalid data"""
        self.client.login(username='testuser', password='password')

        data = {
            'email': 'invalid-email',  # Invalid
            'first_name': 'John',
            'last_name': 'Updated'
        }

        response = self.client.post(reverse('update_volunteer', args=[self.volunteer.pk]), data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/update_volunteer.html')

    # Delete Volunteer Tests
    def test_delete_volunteer_unauthenticated(self):
        """Test delete volunteer requires authentication"""
        response = self.client.get(reverse('delete_volunteer', args=[self.volunteer.pk]))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('delete_volunteer', args=[self.volunteer.pk])}")

    def test_delete_volunteer_get(self):
        """Test delete volunteer GET request (confirmation page)"""
        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('delete_volunteer', args=[self.volunteer.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/delete_confirm.html')

    @patch('volunteers.views.delete_hubspot_contact')
    def test_delete_volunteer_post(self, mock_delete_hubspot):
        """Test delete volunteer POST request"""
        mock_delete_hubspot.return_value = True

        self.client.login(username='testuser', password='password')
        response = self.client.post(reverse('delete_volunteer', args=[self.volunteer.pk]))
        self.assertRedirects(response, reverse('view_volunteers'))
        self.assertFalse(Volunteer.objects.filter(pk=self.volunteer.pk).exists())

    # Approve Volunteer Tests
    def test_approve_volunteer_staff_required(self):
        """Test approve volunteer requires staff user"""
        self.client.login(username='testuser', password='password')  # Not staff
        response = self.client.get(reverse('approve_volunteer', args=[self.volunteer.pk]))
        self.assertEqual(response.status_code, 403)  # Forbidden

    @patch('volunteers.views.create_hubspot_contact')
    def test_approve_volunteer_staff(self, mock_hubspot):
        """Test approve volunteer by staff user"""
        mock_hubspot.return_value = 'hubspot_id_456'

        self.client.login(username='staffuser', password='password')
        response = self.client.get(reverse('approve_volunteer', args=[self.volunteer.pk]))
        self.assertRedirects(response, reverse('view_volunteers'))

        self.volunteer.refresh_from_db()
        self.assertTrue(self.volunteer.is_approved)
        self.assertEqual(self.volunteer.approved_by, self.staff_user)

    # Upload CSV Tests
    def test_upload_csv_get(self):
        """Test upload CSV GET request"""
        response = self.client.get(reverse('upload_csv'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/upload_csv.html')
        self.assertIsInstance(response.context['form'], CSVUploadForm)

    @patch('volunteers.views.create_hubspot_contact')
    def test_upload_csv_post_valid(self, mock_hubspot):
        """Test upload CSV POST with valid file"""
        mock_hubspot.return_value = 'hubspot_id_789'

        csv_content = """email,first_name,last_name,phone
csvvolunteer@example.com,Csv,Volunteer,1112223333"""
        csv_file = SimpleUploadedFile("test.csv", csv_content.encode(), content_type="text/csv")

        response = self.client.post(reverse('upload_csv'), {'csv_file': csv_file})
        self.assertRedirects(response, reverse('view_volunteers'))

        volunteer = Volunteer.objects.get(email='csvvolunteer@example.com')
        self.assertEqual(volunteer.first_name, 'Csv')
        self.assertEqual(volunteer.last_name, 'Volunteer')

    def test_upload_csv_post_invalid_file(self):
        """Test upload CSV POST with invalid file"""
        response = self.client.post(reverse('upload_csv'), {})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/upload_csv.html')
        self.assertFalse(response.context['form'].is_valid())

    # HubSpot Contact Detail Tests
    def test_view_contact_hubspot_unauthenticated(self):
        """Test HubSpot contact detail requires authentication"""
        response = self.client.get(reverse('view_contact_hubspot', args=['test@example.com']))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('view_contact_hubspot', args=['test@example.com'])}")

    @patch('volunteers.views.get_hubspot_contact')
    def test_view_contact_hubspot_authenticated(self, mock_get_contact):
        """Test HubSpot contact detail renders correctly"""
        mock_contact = {'id': '123', 'properties': {'firstname': 'John'}}
        mock_get_contact.return_value = mock_contact

        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('view_contact_hubspot', args=['test@example.com']))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/hubspot_contact_detail.html')
        self.assertEqual(response.context['contact'], mock_contact)

    @patch('volunteers.views.get_hubspot_contact')
    def test_view_contact_hubspot_not_found(self, mock_get_contact):
        """Test HubSpot contact detail when contact not found"""
        mock_get_contact.return_value = None

        self.client.login(username='testuser', password='password')
        response = self.client.get(reverse('view_contact_hubspot', args=['notfound@example.com']))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'volunteers/hubspot_contact_detail.html')
        self.assertIn('error', response.context)


class VolunteerAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='password')
        self.staff_user = User.objects.create_user(username='staffuser', password='password', is_staff=True)

        self.volunteer = Volunteer.objects.create(
            email='api@example.com',
            first_name='API',
            last_name='Test',
        )

    # API ViewSet Tests
    def test_volunteer_viewset_list_unauthenticated(self):
        """Test Volunteer ViewSet list requires authentication"""
        response = self.client.get('/api/volunteers/')
        self.assertEqual(response.status_code, 401)  # Unauthorized

    def test_volunteer_viewset_list_authenticated(self):
        """Test Volunteer ViewSet list for authenticated user"""
        self.client.login(username='testuser', password='password')
        response = self.client.get('/api/volunteers/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('results', response.json())

    # Approve Volunteer API Tests
    def test_approve_volunteer_api_unauthenticated(self):
        """Test approve volunteer API requires authentication"""
        response = self.client.post(f'/api/volunteers/{self.volunteer.pk}/approve/')
        self.assertEqual(response.status_code, 401)

    @patch('volunteers.views.create_hubspot_contact')
    def test_approve_volunteer_api_authenticated(self, mock_hubspot):
        """Test approve volunteer API for authenticated user"""
        mock_hubspot.return_value = 'hubspot_id_api'

        self.client.login(username='testuser', password='password')
        response = self.client.post(f'/api/volunteers/{self.volunteer.pk}/approve/')
        self.assertEqual(response.status_code, 200)

        self.volunteer.refresh_from_db()
        self.assertTrue(self.volunteer.is_approved)

    def test_approve_volunteer_api_already_approved(self):
        """Test approve volunteer API when already approved"""
        self.volunteer.is_approved = True
        self.volunteer.save()

        self.client.login(username='testuser', password='password')
        response = self.client.post(f'/api/volunteers/{self.volunteer.pk}/approve/')
        self.assertEqual(response.status_code, 400)

    # HubSpot Contact API Tests
    def test_hubspot_contact_api_unauthenticated(self):
        """Test HubSpot contact API requires authentication"""
        response = self.client.get('/api/hubspot-contact/?email=test@example.com')
        self.assertEqual(response.status_code, 401)

    @patch('volunteers.views.get_hubspot_contact')
    def test_hubspot_contact_api_authenticated(self, mock_get_contact):
        """Test HubSpot contact API for authenticated user"""
        mock_contact = {'id': '123', 'properties': {'firstname': 'John'}}
        mock_get_contact.return_value = mock_contact

        self.client.login(username='testuser', password='password')
        response = self.client.get('/api/hubspot-contact/?email=test@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), mock_contact)

    def test_hubspot_contact_api_no_params(self):
        """Test HubSpot contact API with no parameters"""
        self.client.login(username='testuser', password='password')
        response = self.client.get('/api/hubspot-contact/')
        self.assertEqual(response.status_code, 400)

    @patch('volunteers.views.get_hubspot_contact')
    def test_hubspot_contact_api_not_found(self, mock_get_contact):
        """Test HubSpot contact API when contact not found"""
        mock_get_contact.return_value = None

        self.client.login(username='testuser', password='password')
        response = self.client.get('/api/hubspot-contact/?email=notfound@example.com')
        self.assertEqual(response.status_code, 404)


class FormTests(TestCase):
    def test_volunteer_form_valid(self):
        """Test VolunteerForm with valid data"""
        data = {
            'email': 'formtest@example.com',
            'first_name': 'Form',
            'last_name': 'Test',
            'phone': '1234567890',
            'address': 'Form Address',
            'gender': 'Other',
            'skills': 'Form Skills',
            'availability': 'Form Availability'
        }
        form = VolunteerForm(data=data)
        self.assertTrue(form.is_valid())

    def test_volunteer_form_invalid_email(self):
        """Test VolunteerForm with invalid email"""
        data = {
            'email': 'invalid-email',
            'first_name': 'Form',
            'last_name': 'Test'
        }
        form = VolunteerForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)

    def test_csv_upload_form_valid(self):
        """Test CSVUploadForm with valid file"""
        csv_content = b"email,first_name,last_name\ncsv@example.com,Csv,Test"
        uploaded_file = SimpleUploadedFile("test.csv", csv_content, content_type="text/csv")
        form = CSVUploadForm(files={'csv_file': uploaded_file})
        self.assertTrue(form.is_valid())

    def test_csv_upload_form_no_file(self):
        """Test CSVUploadForm without file"""
        form = CSVUploadForm(files={})
        self.assertFalse(form.is_valid())


class ModelTests(TestCase):
    def test_volunteer_str(self):
        """Test Volunteer model string representation"""
        volunteer = Volunteer.objects.create(
            email='strtest@example.com',
            first_name='String',
            last_name='Test'
        )
        expected = "String Test - strtest@example.com"
        self.assertEqual(str(volunteer), expected)

    def test_volunteer_ordering(self):
        """Test Volunteer model ordering by created_at desc"""
        volunteer1 = Volunteer.objects.create(
            email='first@example.com',
            first_name='First',
            last_name='Volunteer'
        )
        volunteer2 = Volunteer.objects.create(
            email='second@example.com',
            first_name='Second',
            last_name='Volunteer'
        )
        volunteers = list(Volunteer.objects.all())
        self.assertEqual(volunteers[0], volunteer2)  # Most recent first
        self.assertEqual(volunteers[1], volunteer1)

    def test_volunteer_unique_email(self):
        """Test Volunteer email uniqueness"""
        Volunteer.objects.create(
            email='unique@example.com',
            first_name='Unique',
            last_name='Test'
        )
        with self.assertRaises(Exception):  # IntegrityError
            Volunteer.objects.create(
                email='unique@example.com',
                first_name='Duplicate',
                last_name='Test'
            )
