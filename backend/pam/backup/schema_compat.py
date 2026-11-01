"""Only the exact pre-reference schema and current trusted schema are readable."""
from django.db.migrations.loader import MigrationLoader
from .restore import RestoreInvalid

REFERENCE_MIGRATION=('market','0021_bond_reference_snapshot')
DCA_MIGRATION=('accounts','0008_independent_dca_plan')

def trusted_migrations(value):
    current=set(MigrationLoader(None).disk_migrations)
    if type(value)is not list or any(type(x)is not list or len(x)!=2 or any(type(y)is not str for y in x)for x in value):
        return False
    recorded={tuple(x)for x in value}
    if value!=[list(x)for x in sorted(recorded)]:return False
    optional={REFERENCE_MIGRATION,DCA_MIGRATION}&current
    return any(recorded==current-removed for removed in (
        set(), *({item} for item in optional), optional))

def targets(value,loader):
    if not trusted_migrations(value):raise RestoreInvalid('Untrusted historical schema.')
    allowed={tuple(x)for x in value}
    return sorted(key for key in allowed if not any(child.key in allowed for child in loader.graph.node_map[key].children))
