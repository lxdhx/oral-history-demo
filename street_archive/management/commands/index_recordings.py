from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from config.recording_tools import ToolError, encode_parts
from street_archive.models import Recording, Segment


class Command(BaseCommand):
    help = '为已发布的街巷录音补建缺失的语义向量。'

    def add_arguments(self, parser):
        parser.add_argument('--rebuild', action='store_true', help='重新生成所有已发布片段的向量。')

    def handle(self, *args, **options):
        published = Recording.objects.filter(status=Recording.Status.PUBLISHED)
        count = 0
        for pk in published.values_list('pk', flat=True):
            with transaction.atomic():
                row = published.select_for_update().filter(pk=pk).first()
                if row is None:
                    continue
                parts = [part for part in row.segments.all() if options['rebuild'] or not part.vector]
                if not parts:
                    continue
                try:
                    vectors = encode_parts([{'text': part.text} for part in parts])
                except (ToolError, OSError, ImportError, RuntimeError, ValueError) as exc:
                    raise CommandError(f'录音 {pk} 的索引生成失败：{exc}') from exc
                for part, vector in zip(parts, vectors, strict=True):
                    part.vector = vector
                Segment.objects.bulk_update(parts, ['vector'], batch_size=64)
                count += len(parts)
        self.stdout.write(self.style.SUCCESS(f'已更新 {count} 个公开片段的语义向量。'))
