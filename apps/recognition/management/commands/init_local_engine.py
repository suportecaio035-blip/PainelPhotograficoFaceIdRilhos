"""
Django Management Command: Initialize Rilios Face Engine
=========================================================
Sets up PostgreSQL + pgvector schema and validates model files.
"""
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings


class Command(BaseCommand):
    help = 'Initialize Rilios Face Engine: create pgvector schema and verify models'

    def add_arguments(self, parser):
        parser.add_argument(
            '--verify-only',
            action='store_true',
            help='Only verify model files and connection, do not create schema',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force schema recreation (drop existing indexes)',
        )
        parser.add_argument(
            '--test-search',
            action='store_true',
            help='Run a test search after initialization',
        )

    def handle(self, *args, **options):
        verify_only = options['verify_only']
        force = options['force']
        test_search = options['test_search']

        self.stdout.write(self.style.NOTICE('=== Rilios Face Engine Initialization ==='))

        # Check settings
        detector_path = getattr(settings, 'RILIOS_DETECTOR_PATH', '')
        embedder_path = getattr(settings, 'RILIOS_EMBEDDER_PATH', '')
        db_url = getattr(settings, 'RILIOS_DB_URL', '')

        if not all([detector_path, embedder_path, db_url]):
            raise CommandError(
                'Missing required settings: RILIOS_DETECTOR_PATH, '
                'RILIOS_EMBEDDER_PATH, RILIOS_DB_URL'
            )

        # Verify model files exist
        import os
        for name, path in [('Detector', detector_path), ('Embedder', embedder_path)]:
            if not os.path.exists(path):
                raise CommandError(f'{name} model not found: {path}')
            size_mb = os.path.getsize(path) / (1024 * 1024)
            self.stdout.write(f'  ✓ {name}: {path} ({size_mb:.1f} MB)')

        # Test database connection
        self.stdout.write('\nTesting database connection...')
        try:
            from apps.recognition.core.stores.pgvector import PgVectorStore, VectorStoreConfig

            store = PgVectorStore()
            store.initialize(db_url)

            if store.health_check():
                self.stdout.write(self.style.SUCCESS('  ✓ Database connection OK'))
            else:
                raise CommandError('Database health check failed')

            if not verify_only:
                self.stdout.write('\nCreating schema...')
                store.create_schema()
                self.stdout.write(self.style.SUCCESS('  ✓ Schema created/verified'))

                if force:
                    self.stdout.write('Rebuilding vector index...')
                    store.update_index()
                    self.stdout.write(self.style.SUCCESS('  ✓ Index rebuilt'))

            # Get stats
            stats = store.get_stats()
            self.stdout.write(f'\nStore Statistics:')
            self.stdout.write(f'  Total vectors: {stats.total_vectors}')
            self.stdout.write(f'  Events: {stats.events_count}')
            self.stdout.write(f'  Index size: {stats.index_size_bytes / 1024 / 1024:.1f} MB')
            if stats.last_updated:
                self.stdout.write(f'  Last updated: {stats.last_updated}')

            store.close()

            # Test engine initialization
            self.stdout.write('\nTesting FaceEngine initialization...')
            from apps.recognition.core import create_engine

            engine = create_engine(
                detector_path=detector_path,
                embedder_path=embedder_path,
                db_url=db_url,
                providers=getattr(settings, 'RILIOS_PROVIDERS', None),
            )

            warmup_times = engine.warmup()
            self.stdout.write(self.style.SUCCESS('  ✓ Engine initialized and warmed up'))
            self.stdout.write(f'    Detector: {warmup_times["detector_ms"]:.1f}ms')
            self.stdout.write(f'    Embedder: {warmup_times["embedder_ms"]:.1f}ms')

            engine.release()

            if test_search:
                self.stdout.write('\nTest search requires indexed faces - skipping')

            self.stdout.write(self.style.SUCCESS('\n=== Initialization Complete ==='))

        except Exception as e:
            raise CommandError(f'Initialization failed: {e}')