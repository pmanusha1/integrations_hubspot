# /backend/integrations/hubspot.py

import json
import secrets
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse
import httpx
import asyncio
import base64
from integrations.integration_item import IntegrationItem
from redis_client import add_key_value_redis, get_value_redis, delete_key_redis
from dotenv import load_dotenv
import os

load_dotenv()

CLIENT_ID = os.getenv("HUBSPOT_CLIENT_ID")
CLIENT_SECRET = os.getenv("HUBSPOT_CLIENT_SECRET")
REDIRECT_URI = os.getenv("HUBSPOT_REDIRECT_URI")
SCOPES = os.getenv("HUBSPOT_SCOPES")

AUTHORIZATION_URL = f'https://app.hubspot.com/oauth/authorize?client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}&scope={SCOPES}&response_type=code'

async def authorize_hubspot(user_id, org_id):
    state_data = {
        'state': secrets.token_urlsafe(32),
        'user_id': user_id,
        'org_id': org_id
    }
    encoded_state = base64.urlsafe_b64encode(json.dumps(state_data).encode()).decode('utf-8')
    await add_key_value_redis(f'hubspot_state:{org_id}:{user_id}', json.dumps(state_data), expire=600)
    return f"{AUTHORIZATION_URL}&state={encoded_state}"

async def oauth2callback_hubspot(request: Request):
    if request.query_params.get('error'):
        raise HTTPException(status_code=400, detail=request.query_params.get('error'))
    
    code = request.query_params.get('code')
    encoded_state = request.query_params.get('state')
    state_data = json.loads(base64.urlsafe_b64decode(encoded_state).decode('utf-8'))

    user_id = state_data['user_id']
    org_id = state_data['org_id']
    original_state = state_data['state']

    saved_state = await get_value_redis(f'hubspot_state:{org_id}:{user_id}')
    if not saved_state or original_state != json.loads(saved_state).get('state'):
        raise HTTPException(status_code=400, detail='State does not match.')

    async with httpx.AsyncClient() as client:
        token_response, _ = await asyncio.gather(
            client.post(
                'https://api.hubapi.com/oauth/v1/token',
                data={
                    'grant_type': 'authorization_code',
                    'client_id': CLIENT_ID,
                    'client_secret': CLIENT_SECRET,
                    'redirect_uri': REDIRECT_URI,
                    'code': code
                },
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            ),
            delete_key_redis(f'hubspot_state:{org_id}:{user_id}')
        )

    await add_key_value_redis(f'hubspot_credentials:{org_id}:{user_id}', json.dumps(token_response.json()), expire=3600)

    return HTMLResponse("""
    <html>
        <script>window.close();</script>
    </html>
    """)

async def get_hubspot_credentials(user_id, org_id):
    credentials = await get_value_redis(f'hubspot_credentials:{org_id}:{user_id}')
    if not credentials:
        raise HTTPException(status_code=400, detail='No credentials found.')
    credentials = json.loads(credentials)
    await delete_key_redis(f'hubspot_credentials:{org_id}:{user_id}')
    return credentials

async def get_items_hubspot(credentials) -> list[IntegrationItem]:
    """Fetch all relevant HubSpot objects and map them to IntegrationItem objects"""
    credentials = json.loads(credentials)
    access_token = credentials.get('access_token')
    if not access_token:
        raise HTTPException(status_code=400, detail='No access token.')

    headers = {'Authorization': f'Bearer {access_token}'}

    # HubSpot objects you want to fetch
    object_endpoints = {
        'contacts': 'https://api.hubapi.com/crm/v3/objects/contacts',
        'deals': 'https://api.hubapi.com/crm/v3/objects/deals',
        'companies': 'https://api.hubapi.com/crm/v3/objects/companies'
    }

    items = []

    for obj_type, url in object_endpoints.items():
        has_more = True
        after = None

        while has_more:
            params = {'limit': 100}
            if after:
                params['after'] = after

            response = httpx.get(url, headers=headers, params=params)
            if response.status_code != 200:
                print(f"Failed to fetch {obj_type}: {response.text}")
                break

            data = response.json()
            results = data.get('results', [])

            for r in results:
                item = IntegrationItem(
                    id=r.get('id'),
                    type=obj_type,
                    name=r.get('properties', {}).get('name') or r.get('properties', {}).get('firstname') or r.get('id'),
                    creation_time=r.get('createdAt'),
                    last_modified_time=r.get('updatedAt'),
                    children=list(r.get('associations', {}).keys()) if r.get('associations') else None,
                    delta=json.dumps(r.get('properties'))  # store all properties for inspection
                )
                items.append(item)

            after = data.get('paging', {}).get('next', {}).get('after')
            has_more = bool(after)

    print(f"HubSpot Integration Items: {items}")
    return items
