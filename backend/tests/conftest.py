import os
import tempfile

# Tests must never touch a developer's database: point at a throwaway SQLite file
# before app modules read settings (get_settings is cached).
os.environ.setdefault(
    "OFFICE_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp(prefix='office-test-')}/test.db"
)
