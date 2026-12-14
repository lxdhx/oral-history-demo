import json
from pathlib import Path

from django.conf import settings
from django.db import migrations
from django.utils import timezone


STORIES = ('alley-phone', 'tailor-shop', 'library-cart')


def import_stories(apps, schema_editor):
    alias = schema_editor.connection.alias
    recordings = apps.get_model('street_archive', 'Recording').objects.using(alias)
    segment = apps.get_model('street_archive', 'Segment')
    catalog = Path(settings.BASE_DIR) / 'samples' / 'catalog.json'
    stories = {row['id']: row for row in json.loads(catalog.read_text(encoding='utf-8'))}
    for slug in STORIES:
        row = stories[slug]
        recording = recordings.create(
            slug=slug, title=row['title'], theme=row['theme'], description=row['description'],
            sample_filename=row['filename'], duration_ms=row['duration_ms'], is_demo=True,
            status='published', published_at=timezone.now(),
        )
        segment.objects.using(alias).bulk_create([
            segment(recording=recording, slug=part['id'], text=part['text'], terms=part['terms'],
                    start_ms=part['start_ms'], end_ms=part['end_ms'])
            for part in row['fragments']
        ])


def remove_stories(apps, schema_editor):
    apps.get_model('street_archive', 'Recording').objects.using(schema_editor.connection.alias).filter(
        slug__in=STORIES, is_demo=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('street_archive', '0002_import_samples')]
    operations = [migrations.RunPython(import_stories, remove_stories)]
