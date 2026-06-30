import os

import requests

from ..cli.module_log import Logger


_DEFAULT_AUTH_SERVICE = 'https://api.hypermeteo.com/auth-b2b/authenticate'
_DEFAULT_DATA_SERVICE = 'https://api.hypermeteo.com/b2b-binary/ogc/geoserver/wcs'


def authenticate(auth_service=None, username=None, password=None):
    """
    authenticate - obtain a Bearer auth token from the Hypermeteo B2B API.

    Credentials are read from the HYPERMETEO_USERNAME / HYPERMETEO_PASSWORD
    environment variables unless explicitly provided.

    Returns the token string on success, or None on failure.
    """
    auth_service = auth_service or _DEFAULT_AUTH_SERVICE
    username = username or os.getenv("HYPERMETEO_USERNAME")
    password = password or os.getenv("HYPERMETEO_PASSWORD")
    
    # Check if credentials are provided
    if not username or not password:
        Logger.error('Missing Hypermeteo credentials: HYPERMETEO_USERNAME and/or HYPERMETEO_PASSWORD not set')
        return None
    
    body = {
        "username": username,
        "password": password
    }
    
    try:
        response = requests.post(auth_service, json=body)
        if response.ok:
            return response.json().get('token')
        else:
            Logger.error(f'[{response.status_code}] - Error during Hypermeteo authentication. Server response: {response.content.decode("utf-8")}')
            return None
    except Exception as e:
        Logger.error(f'Exception during Hypermeteo authentication: {str(e)}')
        return None


def get_coverage(data_service, auth_token, coverage_id, lat_range, long_range, time_start, time_end=None):
    """
    get_coverage - perform a WCS GetCoverage request against the Hypermeteo API
    for the given coverage id, spatial bounds and time(s). Returns the raw
    requests.Response (NetCDF body when ok).
    """
    data_service = data_service or _DEFAULT_DATA_SERVICE
    lat_subset = f'Lat({lat_range[0]},{lat_range[1]})'
    long_subset = f'Long({long_range[0]},{long_range[1]})'
    time_subset = (
        f'time("{time_start.isoformat(timespec="milliseconds")}Z","{time_end.isoformat(timespec="milliseconds")}Z")'
        if time_end is not None
        else f'time("{time_start.isoformat(timespec="milliseconds")}Z")'
    )

    headers = {
        "Authorization": f"Bearer {auth_token}"
    }
    params = {
        "request": "GetCoverage",
        "service": "WCS",
        "version": "2.0.0",
        "coverageId": coverage_id,
        "format": "application/x-netcdf",
        "subset": [long_subset, lat_subset, time_subset]
    }

    return requests.get(data_service, headers=headers, params=params)
