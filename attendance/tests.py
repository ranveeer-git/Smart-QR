from io import BytesIO
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import AttendanceSessionForm, StudentAttendanceForm
from .models import AttendancePhoto, AttendanceSession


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


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}, ALLOWED_NETWORK_PREFIX=None)
class StoredPhotoTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user('teacher')
        self.session = AttendanceSession.objects.create(
            faculty=self.teacher, subject_name='Math', branch='Science', semester=1,
            section='A', expiry_time=timezone.now() + timedelta(minutes=10),
            require_photo=True, require_dual_camera=True,
        )
        self.submit_url = reverse('attendance:mark_attendance', args=[
            self.session.session_id, self.session.token
        ])
        self.details = dict(full_name='Test Student', roll_number='A1',
                            semester=1, department='Science', section='A')

    def submit(self, **files):
        with patch('django.core.files.storage.FileSystemStorage._save',
                   side_effect=AssertionError('Attendance photos must persist in the database')):
            return self.client.post(self.submit_url, {**self.details, **files})

    def test_dual_capture_can_be_reopened_from_both_teacher_pages(self):
        response = self.submit(front_photo=CameraSubmissionTests.photo('red'),
                               rear_photo=CameraSubmissionTests.photo('blue'))
        self.assertEqual(response.status_code, 302)
        record = self.session.attendance_records.get()
        self.assertFalse(record.student_photo)
        url = reverse('attendance:student_photo', args=[record.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(User.objects.create_user('other-teacher'))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.session.close_session()
        self.client.force_login(self.teacher)
        for page in ['attendance:session_detail', 'reports:detail']:
            self.assertContains(self.client.get(reverse(page, args=[self.session.pk])), url)
        response = self.client.get(url)
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertIn('no-store', response['Cache-Control'])
        with Image.open(BytesIO(response.content)) as image:
            self.assertEqual(image.size, (128, 48))
        record.delete()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_single_upload_and_duplicate_submission(self):
        self.session.require_dual_camera = False
        self.session.save()
        upload = CameraSubmissionTests.photo('red')
        expected = upload.read()
        upload.seek(0)
        self.assertEqual(self.submit(student_photo=upload).status_code, 302)
        self.submit(student_photo=CameraSubmissionTests.photo('blue'))
        self.assertEqual(bytes(AttendancePhoto.objects.get().data), expected)

    def test_photo_failure_rolls_back_attendance(self):
        with patch.object(AttendancePhoto.objects, 'create', side_effect=RuntimeError('write failed')):
            with self.assertRaises(RuntimeError):
                self.submit(front_photo=CameraSubmissionTests.photo('red'),
                            rear_photo=CameraSubmissionTests.photo('blue'))
        self.assertFalse(self.session.attendance_records.exists())
