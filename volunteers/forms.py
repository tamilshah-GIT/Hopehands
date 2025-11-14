from django import forms
from django.core.validators import EmailValidator
from .models import Volunteer

class VolunteerForm(forms.ModelForm):
    email = forms.EmailField(
        required=True,
        validators=[EmailValidator()],
        widget=forms.EmailInput(attrs={'placeholder': 'example@email.com'})
    )

    class Meta:
        model = Volunteer
        fields = [
            'email', 'first_name', 'last_name', 'phone', 'address',
            'date_of_birth', 'gender', 'skills', 'availability',
            'emergency_contact', 'emergency_phone'
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'skills': forms.Textarea(attrs={'rows': 3}),
            'availability': forms.Textarea(attrs={'rows': 3}),
            'address': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            # Basic email validation - ensure it has proper format
            if '@' not in email or '.' not in email.split('@')[1]:
                raise forms.ValidationError('Please enter a valid email address.')
        return email

class CSVUploadForm(forms.Form):
    csv_file = forms.FileField(
        label='Select CSV file',
        help_text='Upload a CSV file with volunteer data. Columns should include: email, first_name, last_name, phone, address, date_of_birth, gender, skills, availability, emergency_contact, emergency_phone'
    )