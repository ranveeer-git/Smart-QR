"""
Attendance app forms.

Forms:
  - AttendanceSessionForm  : Faculty creates a new session
  - StudentAttendanceForm  : Student fills in their details to mark attendance
"""

from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image
from django.utils import timezone

from .models import AttendanceSession, Subject, Attendance, AttendancePhoto


class AttendanceSessionForm(forms.ModelForm):
    """
    Form for faculty to create a new attendance session.
    Subject field is a dropdown populated from the Subject model.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subject'].empty_label = 'Other — enter a subject manually'
        self.fields['subject_name'].required = False

    class Meta:
        model = AttendanceSession
        fields = [
            'subject', 'subject_name', 'branch',
            'semester', 'section', 'classroom', 'duration_minutes', 'meeting_link',
            'require_photo', 'require_dual_camera',
        ]
        widgets = {
            'require_dual_camera': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'subject': forms.Select(attrs={
                'class': 'form-select',
                'id': 'id_subject',
            }),
            'subject_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Data Structures and Algorithms',
                'id': 'id_subject_name',
            }),
            'branch': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Computer Science Engineering',
            }),
            'semester': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1,
                'max': 8,
                'placeholder': '1–8',
            }),
            'section': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. A, B, C',
            }),
            'classroom': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. CS-301',
            }),
            'duration_minutes': forms.Select(attrs={
                'class': 'form-select',
            }),
            'meeting_link': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. https://meet.google.com/abc-defg-hij',
            }),
            'require_photo': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
                'role': 'switch',
                'id': 'id_require_photo',
            }),
        }
        labels = {
            'subject': 'Subject',
            'subject_name': 'Subject Name',
            'branch': 'Branch / Department',
            'semester': 'Semester',
            'section': 'Section',
            'classroom': 'Classroom / Room Number',
            'duration_minutes': 'Attendance Duration',
            'meeting_link': 'Meeting Link (Optional — Google Meet / Zoom)',
            'require_photo': 'Require Student Photo Submission',
        }

    def clean_require_dual_camera(self):
        return self.cleaned_data['require_photo'] and self.cleaned_data['require_dual_camera']

    def clean_semester(self):
        """Validate semester is between 1 and 8."""
        sem = self.cleaned_data.get('semester')
        if sem and (sem < 1 or sem > 8):
            raise forms.ValidationError('Semester must be between 1 and 8.')
        return sem

    def clean_subject_name(self):
        subject = self.cleaned_data.get('subject')
        if subject:
            return subject.name
        name = self.cleaned_data.get('subject_name', '').strip()
        if not name:
            raise forms.ValidationError('Please enter the subject name.')
        return name


class StudentAttendanceForm(forms.ModelForm):
    """
    Form presented to students when they scan a QR code.
    No authentication required — just basic identity details.
    """

    def __init__(self, *args, **kwargs):
        session = kwargs.pop('session', None)
        super().__init__(*args, **kwargs)
        if session and session.require_photo:
            if session.require_dual_camera:
                del self.fields['student_photo']
                for name in ('front_photo', 'rear_photo'):
                    self.fields[name] = forms.ImageField()
            else:
                self.fields['student_photo'].required = True
        else:
            self.fields.pop('student_photo', None)

    def clean(self):
        cleaned = super().clean()
        if 'front_photo' not in cleaned or 'rear_photo' not in cleaned:
            return cleaned

        frames = []
        for name in ('front_photo', 'rear_photo'):
            upload = cleaned[name]
            try:
                with Image.open(upload) as image:
                    if image.format != 'JPEG' or max(image.size) > 960:
                        raise forms.ValidationError('Retake the photo with both cameras.')
                    frames.append(image.convert('RGB'))
            except (OSError, ValueError) as error:
                raise forms.ValidationError('The capture could not be read. Retake the photo.') from error

        width = sum(frame.width for frame in frames)
        height = max(frame.height for frame in frames)
        combined = Image.new('RGB', (width, height))
        offset = 0
        for frame in frames:
            combined.paste(frame, (offset, (height - frame.height) // 2))
            offset += frame.width
        output = BytesIO()
        combined.save(output, format='JPEG', quality=88)
        self.instance.student_photo = ContentFile(output.getvalue(), name='dual-view.jpg')
        return cleaned

    @transaction.atomic
    def save_submission(self, session, ip_address):
        attendance = self.save(commit=False)
        photo = attendance.student_photo
        attendance.student_photo = None  # This filesystem field holds legacy uploads.
        attendance.session = session
        attendance.ip_address = ip_address
        attendance.save()
        if photo:
            photo.seek(0)
            with Image.open(photo) as image:
                content_type = Image.MIME.get(image.format, 'application/octet-stream')
                photo.seek(0)
                AttendancePhoto.objects.create(
                    attendance=attendance, content_type=content_type, data=photo.read()
                )
        return attendance

    class Meta:
        model = Attendance
        fields = ['full_name', 'roll_number', 'department', 'semester', 'section', 'student_photo']
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Enter your full name',
                'autocomplete': 'name',
            }),
            'roll_number': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'e.g. CS2021001',
                'style': 'text-transform: uppercase;',
            }),
            'department': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'e.g. Computer Science Engineering',
            }),
            'semester': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'min': 1,
                'max': 8,
            }),
            'section': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'e.g. A',
                'style': 'text-transform: uppercase;',
            }),
            'student_photo': forms.FileInput(attrs={
                'class': 'form-control form-control-lg',
                'accept': 'image/*',
                'capture': 'user',
            }),
        }
        labels = {
            'full_name': 'Full Name',
            'roll_number': 'Roll Number',
            'department': 'Department',
            'semester': 'Semester',
            'section': 'Section',
            'student_photo': 'Take/Upload Photo',
        }

    def clean_roll_number(self):
        """Normalize roll number to uppercase."""
        return self.cleaned_data.get('roll_number', '').strip().upper()

    def clean_section(self):
        """Normalize section to uppercase."""
        return self.cleaned_data.get('section', '').strip().upper()

    def clean_semester(self):
        """Validate semester range."""
        sem = self.cleaned_data.get('semester')
        if sem and (sem < 1 or sem > 8):
            raise forms.ValidationError('Please enter a valid semester (1–8).')
        return sem
