import os

# Tests use a throwaway in-memory SQLite database; set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-bytes-long-for-hs256")
