"""
Centralized initialization for Google GenAI Client to handle authentication logic.
"""

from google import genai
from hiring_assistant.config import settings

def get_genai_client() -> genai.Client:
    """
    Returns a genai.Client initialized with either an API key or Vertex AI parameters.
    The 'google-genai' library raises ValueError if project/location and api_key are 
    provided simultaneously.
    """
    key = (settings.google_api_key or "").strip()
    
    if key:
        # If API key is provided, use it. Project/location must be None.
        return genai.Client(api_key=key)
    
    # Fall back to Vertex AI authentication (ADC) using project and location.
    project = (settings.gcp_project_id or "").strip()
    location = (settings.gcp_region or "").strip()
    
    return genai.Client(
        project=project or None,
        location=location or None,
    )
