"""Preserve the already deployed independent-DCA migration package on reload."""
from pathlib import Path
_extension=Path(__file__).absolute().parent.parent
_base=Path('/home/pamtest/pam-wu040/releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800/backend/pam/accounts/migrations')
__path__=[str(_extension/'accounts/migrations'),str(_base)]
