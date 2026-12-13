"""Create an access key for one person or device.

    .venv\Scripts\python scripts\make_access_key.py

Prints the key (give it to the person; they paste it into their app's Settings) and its
SHA-256 hash (add it to ACCESS_KEY_HASHES in backend/.env, comma-separated). The server
stores only hashes, so a leaked .env does not reveal keys. To revoke a key, remove its hash
and restart the server.
"""

import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.security import hash_key  # noqa: E402

key = "tc_" + secrets.token_urlsafe(24)
print("Access key (give to the user, shown once):", key)
print("Hash (add to ACCESS_KEY_HASHES):           ", hash_key(key))
