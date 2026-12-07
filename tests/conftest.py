import os
import tempfile

# Isolate every test run from the user's real ~/.jobforge state.
os.environ.setdefault("JOBFORGE_HOME", tempfile.mkdtemp(prefix="jobforge-test-"))
os.environ.setdefault("JOBFORGE_AUTO_SUBMIT", "false")
