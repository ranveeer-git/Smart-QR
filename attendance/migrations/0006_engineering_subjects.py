from django.db import migrations


def add_engineering_subjects(apps, schema_editor):
    subjects = apps.get_model('attendance', 'Subject').objects.using(schema_editor.connection.alias)
    for code, name, department, semester in [
        ('CS301', 'Data Structures and Algorithms', 'CSE', 3),
        ('CS302', 'Database Management Systems', 'CSE', 3),
        ('CS401', 'Operating Systems', 'CSE', 4),
        ('CS402', 'Computer Networks', 'CSE', 4),
        ('MA201', 'Engineering Mathematics', 'MATH', 2),
        ('EE301', 'Circuit Theory', 'Electrical Engineering', 3),
        ('EC301', 'Digital Electronics', 'Electronics Engineering', 3),
        ('ME301', 'Engineering Thermodynamics', 'Mechanical Engineering', 3),
        ('CE301', 'Strength of Materials', 'Civil Engineering', 3),
    ]:
        subjects.get_or_create(code=code, defaults={
            'name': name, 'department': department, 'semester': semester,
        })


class Migration(migrations.Migration):
    dependencies = [('attendance', '0005_persistent_attendance_photos')]
    operations = [migrations.RunPython(add_engineering_subjects, migrations.RunPython.noop)]
