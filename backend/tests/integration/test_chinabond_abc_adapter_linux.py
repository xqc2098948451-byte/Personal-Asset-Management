"""Linux adapter: actual registered transport/TLS + admitted V19 disk storage.

DNS and numeric port routing are test-only seams into the isolated loopback
namespace. Profile, request, TLS hostname/verification and peer checks stay real.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest
from django.db import connections

from pam.market import official_network, official_transport, source_policy
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_chinabond_abc_adapter import feature, payload, raw
from tests.integration.test_official_transport_linux import certificates, TLSServer, trust, Clock, PUBLIC_FIXTURE_IP

pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='Actual Linux adapter/storage qualification')


@pytest.fixture(scope='session')
def china_certificates(certificates):
    root = certificates['ca'].parent
    key, csr, cert, extensions = [root/name for name in ('china-key.pem','china.csr','china.pem','china.ext')]
    extensions.write_text('subjectAltName=DNS:www.chinabond.com.cn\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n',encoding='ascii')
    subprocess.run(['openssl','req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=www.chinabond.com.cn',
        '-keyout',str(key),'-out',str(csr)],check=True,capture_output=True)
    subprocess.run(['openssl','x509','-req','-in',str(csr),'-CA',str(certificates['ca']),'-CAkey',str(root/'root-key.pem'),
        '-set_serial','7','-days','2','-extfile',str(extensions),'-out',str(cert)],check=True,capture_output=True)
    return dict(ca=certificates['ca'],cert=cert,key=key)


@pytest.mark.parametrize('size', [0,1,233])
def test_exact_profile_through_real_tls_coordinator_and_v19_storage(env, china_certificates, monkeypatch, size):
    body = raw(payload(size))
    with TLSServer(china_certificates['cert'],china_certificates['key'],body=body) as server:
        original_connect = socket.socket.connect
        def synthetic_route(sock, address):
            assert address == (PUBLIC_FIXTURE_IP,443), 'Unexpected adapter destination'
            return original_connect(sock,(PUBLIC_FIXTURE_IP,server.port))
        monkeypatch.setattr(socket.socket,'connect',synthetic_route)
        def resolve(profile, *_):
            assert (profile.profile_id,profile.host,profile.port) == ('CHINABOND_ABC_0002','www.chinabond.com.cn',443)
            return PUBLIC_FIXTURE_IP
        monkeypatch.setattr(official_transport,'_resolve_public',resolve)
        trust(monkeypatch,china_certificates['ca'])
        source_policy.configure_policy('bond_refresh',expected_version=1,enabled=True)
        transport = official_transport.GenericOfficialSourceTransport(source_policy.SourceCoordinator(clock=Clock()))
        result = feature().ChinaBondABCAdapter(transport,env['store']).fetch(quotation_date='2026-10-19')
        assert len(server.requests) == server.connections == 1
        head, request = server.requests[0].split(b'\r\n\r\n',1)
        assert head.startswith(b'POST /dbiw/getCashAndNewIssueBondQuotation HTTP/1.1\r\n')
        assert b'Host: www.chinabond.com.cn\r\n' in head+b'\r\n'
        assert request == b'{"quotationDate":"2026-10-19","traderCode":"0002","bondFeature":"","bondNameAbbr":"","remTerm":"","sortInfoForFirstTab":"","sortInfoForSecondTab":""}'
    assert len(result.rows) == size and result.request_context_date == '2026-10-19'
    assert env['store'].read(result.raw_sha256) == body
    assert env['m'].RawBodyWriteIntent.objects.get().state == 'PUBLISHED'
    assert env['m'].SourceRefreshAttempt.objects.get().phase == 'COMPLETED'
    assert env['m'].Observation.objects.count() == 0


CHILD = '''
import json,os,sys
os.environ['DJANGO_SETTINGS_MODULE']='pam.config.settings'
import django;django.setup()
from pam.market.evidence import BodyStore
from pam.market.official_transport import GenericOfficialSourceTransport
from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
from tests.collector.test_body_write_intents import wire
from tests.collector.test_chinabond_abc_adapter import raw
client=GenericOfficialSourceTransport(None)
client.request=lambda profile_id,quotation_date:wire(raw())
result=ChinaBondABCAdapter(client,BodyStore(sys.argv[1])).fetch(quotation_date=sys.argv[2])
print(json.dumps(dict(evidence=str(result.raw_evidence_id),hash=result.raw_sha256,day=result.request_context_date)))
'''


def test_fresh_processes_same_body_keep_distinct_durable_request_provenance(env):
    connections.close_all()
    child_env = {**os.environ,'PAM_DB_PATH':str(env['db']),'PYTHONDONTWRITEBYTECODE':'1'}
    results=[]
    for day in ['2026-10-12','2026-10-13']:
        p=subprocess.run([sys.executable,'-c',CHILD,str(env['store'].root),day],env=child_env,capture_output=True,text=True,timeout=45)
        assert p.returncode == 0,p.stderr
        results.append(json.loads(p.stdout))
    assert results[0]['hash'] == results[1]['hash'] and results[0]['evidence'] != results[1]['evidence']
    assert [r['day'] for r in results] == ['2026-10-12','2026-10-13']
    assert env['m'].RawBody.objects.count() == 1
    assert env['m'].RawMarketEvidence.objects.count() == env['m'].RawBodyWriteIntent.objects.count() == 2
    assert env['m'].RetentionPin.objects.count() == 2 and env['m'].Observation.objects.count() == 0
