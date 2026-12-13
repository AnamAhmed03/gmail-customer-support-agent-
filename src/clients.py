import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from groq import Groq
from src.logger import logger
from dotenv import load_dotenv
from google.auth.exceptions import RefreshError

# Load environment variables for local testing
load_dotenv()

# Combined scopes for both Gmail and Google Drive
SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    'https://www.googleapis.com/auth/drive.readonly'
]

def get_google_credentials():
    """
    Load Google OAuth 2.0 credentials using the refresh token from environment variables.
    """
    client_id = os.getenv('GOOGLE_CLIENT_ID')
    client_secret = os.getenv('GOOGLE_CLIENT_SECRET')
    refresh_token = os.getenv('GOOGLE_REFRESH_TOKEN')
    
    if not all([client_id, client_secret, refresh_token]):
        logger.error("Google credentials missing from environment variables.")
        raise ValueError("Missing GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, or GOOGLE_REFRESH_TOKEN.")
        
    # Build the credentials object. The access token is set to None because 
    # the client will automatically use the refresh token to get a new one.
    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES
    )
    
    return creds

def get_gmail_client():
    """
    Initialize and return the Gmail API client.
    Fails hard if the refresh token is invalid.
    """
    creds = get_google_credentials()
    try:
        service = build('gmail', 'v1', credentials=creds)
        logger.info("Successfully initialized Gmail API client.")
        return service
    except RefreshError as e:
        logger.critical("Failed to refresh Google OAuth token. The token may be revoked or expired.", exc_info=True)
        raise e  # Fail hard for GitHub Actions
    except Exception as e:
        logger.error("Failed to initialize Gmail API client.", exc_info=True)
        raise e

def get_drive_client():
    """
    Initialize and return the Google Drive API client.
    Fails hard if the refresh token is invalid.
    """
    creds = get_google_credentials()
    try:
        service = build('drive', 'v3', credentials=creds)
        logger.info("Successfully initialized Google Drive API client.")
        return service
    except RefreshError as e:
        logger.critical("Failed to refresh Google OAuth token. The token may be revoked or expired.", exc_info=True)
        raise e  # Fail hard for GitHub Actions
    except Exception as e:
        logger.error("Failed to initialize Google Drive API client.", exc_info=True)
        raise e

def get_groq_client():
    """
    Initialize and return the Groq API client.
    """
    api_key = os.getenv('GROQ_API_KEY')
    if not api_key:
        logger.error("GROQ_API_KEY missing from environment variables.")
        raise ValueError("Missing GROQ_API_KEY.")
    
    client = Groq(api_key=api_key)
    logger.info("Successfully initialized Groq API client.")
    return client
