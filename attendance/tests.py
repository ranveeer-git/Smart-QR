from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image

from .forms import AttendanceSessionForm, StudentAttendanceForm
from .models import AttendanceSession


class CameraSubmissionTests(SimpleTestCase):
    def setUp(self):
        self.session = AttendanceSession(require_photo=True, require_dual_camera=True)
        self.details = dict(full_name='Test Student', roll_number='A1',
                            semester=1, department='Science', section='A')

    @staticmethod
    def photo(color):
        output = BytesIO()
        Image.new('RGB', (64, 48), color).save(output, format='JPEG')
        return SimpleUploadedFile('capture.jpg', output.getvalue(), 'image/jpeg')

    def test_dual_submission_combines_front_then_back(self):
        form = StudentAttendanceForm(self.details, {
            'front_photo': self.photo('red'), 'rear_photo': self.photo('blue')
        }, session=self.session)
        self.assertTrue(form.is_valid(), form.errors)
        with Image.open(form.save(commit=False).student_photo) as combined:
            self.assertEqual(combined.size, (128, 48))
            self.assertGreater(combined.getpixel((32, 24))[0], 245)
            self.assertGreater(combined.getpixel((96, 24))[2], 245)

    def test_dual_submission_requires_both_frames(self):
        form = StudentAttendanceForm(self.details, {
            'front_photo': self.photo('red'), 'student_photo': self.photo('blue')
        }, session=self.session)
        self.assertIn('rear_photo', form.errors)

    def test_existing_photo_modes(self):
        self.session.require_dual_camera = False
        form = StudentAttendanceForm(self.details, session=self.session)
        self.assertIn('student_photo', form.errors)
        self.session.require_photo = False
        form = StudentAttendanceForm(self.details, session=self.session)
        self.assertTrue(form.is_valid(), form.errors)

    def test_teacher_must_enable_photos_for_dual_capture(self):
        form = AttendanceSessionForm({'require_dual_camera': 'on'})
        form.is_valid()
        self.assertFalse(form.cleaned_data['require_dual_camera'])
