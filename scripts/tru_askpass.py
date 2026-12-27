"""ssh asks this for the password of one login (tru_login.py puts it into the environment of its own ssh)."""
import os
import sys

sys.stdout.buffer.write((os.environ.get('TRU_ASKPASS_PASSWORD', '') + '\n').encode('utf-8'))
