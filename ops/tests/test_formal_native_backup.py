import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


FORMAL_ROOT = Path('/home/pamtest/pam-formal-staging')
ENVIRONMENT = {
    'DJANGO_SETTINGS_MODULE': 'pam.config.formal',
    'PAM_ENVIRONMENT': 'formal',
    'PAM_FORMAL_PG_DATABASE': 'pam_formal_published',
    'PAM_FORMAL_PG_PORT': '55443',
    'PAM_FORMAL_PG_USER': 'pam_formal_application',
}
GiB = 1024**3


class FormalNativeBackupTest(unittest.TestCase):
    def test_only_the_exact_formal_application_binding_is_admitted(self):
        from ops.server.formal_native_backup import PreflightRejected, validate_environment

        validate_environment(ENVIRONMENT, FORMAL_ROOT)
        for field, value in (
            ('DJANGO_SETTINGS_MODULE', 'pam.config.production'),
            ('PAM_ENVIRONMENT', 'isolated_linux_test'),
            ('PAM_FORMAL_PG_DATABASE', 'pam_formal_candidate'),
            ('PAM_FORMAL_PG_PORT', '55432'),
            ('PAM_FORMAL_PG_USER', 'pam_formal_owner'),
            ('PAM_MANAGED_RESTORE_DATABASE', 'pam_formal_restore_test'),
            ('PGHOST', 'unapproved.example'),
        ):
            with self.subTest(field=field), self.assertRaises(PreflightRejected):
                validate_environment({**ENVIRONMENT, field: value}, FORMAL_ROOT)
        with self.assertRaises(PreflightRejected):
            validate_environment(ENVIRONMENT, FORMAL_ROOT.with_name('pam-wu040'))

    def test_source_is_loopback_and_uses_the_dedicated_backup_role(self):
        from ops.server.formal_native_backup import PreflightRejected, verify_source_identity

        identity = ('127.0.0.1', 55443, 'pam_formal_published', 'pam_formal_backup', 'pam_formal_backup', False)
        verify_source_identity(identity)
        for index, value in ((0, None), (1, 55444), (2, 'pam_rehearsal_live'),
                             (3, 'pam_formal_application'), (4, 'pam_formal_application'), (5, True)):
            with self.subTest(index=index), self.assertRaises(PreflightRejected):
                verify_source_identity(identity[:index] + (value,) + identity[index + 1:])

    def test_sensitive_columns_are_refused_even_if_other_columns_can_be_read(self):
        from ops.server.formal_native_backup import PreflightRejected, verify_source_columns

        sensitive = [('public', 'auth_user', 'password', False),
                     ('public', 'managed_accounts_managedaccount', 'activation_digest', False),
                     ('public', 'managed_accounts_managedaccount', 'activation_expires_at', False),
                     ('public', 'managed_accounts_managedaccount', 'reset_digest', False),
                     ('public', 'managed_accounts_managedaccount', 'reset_expires_at', False),
                     ('public', 'django_session', 'session_key', False),
                     ('public', 'django_session', 'session_data', False),
                     ('public', 'authentication_loginattempt', 'identifier', False),
                     ('pam_private', 'market_capability_key', 'key', False)]
        ordinary = [('public', 'auth_user', 'username', True),
                    ('public', 'managed_accounts_managedaccount', 'state', True),
                    ('public', 'accounts_cashposition', 'id', True)]
        verify_source_columns(sensitive + ordinary)
        for column in sensitive + ordinary:
            changed = [(*row[:3], not row[3]) if row == column else row for row in sensitive + ordinary]
            with self.subTest(column=column[:3]), self.assertRaises(PreflightRejected):
                verify_source_columns(changed)
        with self.assertRaises(PreflightRejected):
            verify_source_columns(sensitive[1:] + ordinary)

    def test_capacity_accounts_for_working_space_before_the_ten_gib_floor(self):
        from ops.server.formal_native_backup import PreflightRejected, check_space

        reserve = check_space(GiB, 15 * GiB)
        self.assertGreaterEqual(reserve, GiB)
        self.assertEqual(check_space(GiB, 10 * GiB + reserve), reserve)
        with self.assertRaises(PreflightRejected):
            check_space(GiB, 10 * GiB + reserve - 1)
        with self.assertRaises(PreflightRejected):
            check_space(0, 100 * GiB)

    @unittest.skipUnless(os.name == 'posix', 'requires POSIX file modes')
    def test_reads_only_a_private_bounded_unlinked_password_file(self):
        from ops.server.formal_native_backup import PreflightRejected, read_backup_password

        with TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'backup.password'
            source.write_text('synthetic preflight credential\n', encoding='utf-8')
            source.chmod(0o600)
            self.assertEqual(read_backup_password(source), 'synthetic preflight credential')
            source.chmod(0o644)
            with self.assertRaises(PreflightRejected):
                read_backup_password(source)
            source.chmod(0o600)
            link = root / 'backup-link.password'
            link.symlink_to(source)
            with self.assertRaises(PreflightRejected):
                read_backup_password(link)
            source.write_text('x' * 257 + '\n', encoding='utf-8')
            with self.assertRaises(PreflightRejected):
                read_backup_password(source)
