import json
from pathlib import Path

from django.conf import settings
from django.db import migrations
from django.utils import timezone


DEMO_IDS = ('east-street', 'dragon-boat', 'morning-market', 'open-air-cinema', 'bicycle-shop')


def import_samples(apps, schema_editor):
    recording_model = apps.get_model('street_archive', 'Recording')
    segment_model = apps.get_model('street_archive', 'Segment')
    alias = schema_editor.connection.alias
    catalog = Path(settings.BASE_DIR) / 'samples' / 'catalog.json'
    samples = {row['id']: row for row in json.loads(catalog.read_text(encoding='utf-8'))}
    for slug in DEMO_IDS:
        row = samples[slug]
        recording = recording_model.objects.using(alias).create(
            slug=slug, title=row['title'], theme=row['theme'], description=row['description'],
            sample_filename=row['filename'], duration_ms=row['duration_ms'], is_demo=True,
            status='published', published_at=timezone.now(),
        )
        segment_model.objects.using(alias).bulk_create([
            segment_model(recording=recording, slug=part['id'], start_ms=part['start_ms'],
                          end_ms=part['end_ms'], text=part['text'], terms=part['terms'],
                          fallback_terms=part.get('fallback_terms', []))
            for part in row['fragments']
        ])


def remove_samples(apps, schema_editor):
    apps.get_model('street_archive', 'Recording').objects.using(schema_editor.connection.alias).filter(
        slug__in=DEMO_IDS, is_demo=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('street_archive', '0001_initial')]
    operations = [migrations.RunPython(import_samples, remove_samples)]
