"""Django management entry point. Do not create/migrate application data in WU-001."""

import os
import sys

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
    execute_from_command_line(sys.argv)
