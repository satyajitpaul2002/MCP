import httpx
import os
import json
import sys
from dotenv import load_dotenv

load_dotenv()

class RocketReachService:
    def __init__(self):
        self.api_key = os.getenv("ROCKETREACH_API_KEY")
        self.base_url = "https://api.rocketreach.co/api/v2"
        self.headers = {
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
            "accept": "application/json"
        }

    async def search_person(self, name_query: str):
        endpoint = f"{self.base_url}/person/search"
        # RocketReach requires facets to be arrays
        payload = {
            "query": {
                "name": [name_query]
            }
        }
        
        print(f"[DEBUG] Calling RocketReach API: {endpoint}", file=sys.stderr)
        print(f"[DEBUG] Payload: {json.dumps(payload)}", file=sys.stderr)
        
        async with httpx.AsyncClient() as client:
            response = await client.post(endpoint, json=payload, headers=self.headers)
            if response.status_code != 200:
                print(f"[ERROR] RocketReach API failed: {response.status_code} - {response.text}", file=sys.stderr)
                return {"error": response.status_code, "message": response.text}
            
            return response.json()
