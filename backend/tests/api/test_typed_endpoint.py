from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import resolve
from rest_framework.request import Request

from pam.api.common import TypedEndpoint, endpoint_path, envelope_response, single_query
from pam.api.schemas import ENDPOINTS


def test_exported_contract_paths_resolve_to_typed_endpoints():
    for route in ENDPOINTS:
        callback = resolve(route).func
        assert callback.cls is TypedEndpoint
        assert not callback.csrf_exempt


def test_endpoint_maintains_json_wire_contract_for_non_json_accept():
    def handler(request):
        assert isinstance(request, Request)
        query = single_query(request, {'selector'})
        return envelope_response(request, query, 'example-v1', status=201)

    callback = endpoint_path('example/', handler, name='example').callback
    request = RequestFactory().get('/example/?selector=x', HTTP_ACCEPT='text/html')
    request.user = AnonymousUser()
    request.request_id = 'typed-test'
    response = callback(request)
    assert response.status_code == 201
    assert response['Content-Type'] == 'application/json'
    assert response['Cache-Control'] == 'no-store'
    assert response.content == (
        b'{"data": {"selector": "x"}, "schema_version": "example-v1", "request_id": "typed-test"}'
    )
