# Google Workspace OAuth Setup Guide

To allow your Hackathon application (and its MCP servers) to access your Google Calendar and Gmail, you must grant it explicit permission. Because you will be deploying to Google Cloud Shell or Cloud Run (which do not have a graphical web browser), you must generate the authentication token locally on your laptop first.

## Step 1: Create OAuth Credentials in Google Cloud Console

1. Navigate to the [Google Cloud Console](https://console.cloud.google.com/).
2. Select your Hackathon project from the top dropdown.
3. In the search bar, search for **"Google Calendar API"** and click **Enable**.
4. Search for **"Gmail API"** and click **Enable**.
5. Go to **APIs & Services > OAuth consent screen**.
   - Select **External** and click Create.
   - Fill in required fields (App Name, User Support Email, Developer Contact).
   - Under **Test users**, add the personal `@gmail.com` email address you want the Assistant to manage. **(Crucial Step!)**
6. Go to **APIs & Services > Credentials**.
   - Click **+ CREATE CREDENTIALS** > **OAuth client ID**.
   - Select **Desktop app** as the Application type.
   - Name it "Local Dev Client" and click Create.
7. Download the JSON file. Rename it exactly to `credentials.json` and save it to the base directory of your repo (but do not commit it to GitHub!).

## Step 2: Generate the Token Locally

You now have the ID, but you need the active `token.json` which represents your login session.

1. On your **local laptop** (not in Cloud Shell), open a terminal in the repo directory block.
2. Install the necessary lightweight libraries:
   ```bash
   pip install google-auth-oauthlib google-api-python-client
   ```
3. Save the following code to a temporary file called `generate_token.py` in your repo:

```python
import os
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

# If modifying these scopes, delete the file token.json.
SCOPES = [
    'https://www.googleapis.com/auth/calendar.events',
    'https://www.googleapis.com/auth/gmail.send'
]

def main():
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first
    # time.
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
        
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print("Refreshing existing token...")
            creds.refresh(Request())
        else:
            print("No valid token found. Starting browser OAuth flow...")
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
            
        # Save the credentials for the next run
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
            print("Successfully saved token.json!")

if __name__ == '__main__':
    main()
```

4. Run the script: `python generate_token.py`
5. A browser window will open on your laptop. Select your `@gmail.com` account (the one you added as a test user) and click **"Continue"** through the security warnings.
6. A new file `token.json` will be generated in your folder!

## Step 3: Deploy to Cloud Shell / Cloud Run

Now that you have both files locally:
1. Upload both `credentials.json` and `token.json` to your remote Google Cloud Shell workspace.
2. Ensure both files are copied into your Docker container when building for Cloud Run. *(Alternatively, production apps inject these files as Base64 strings via Secret Manager, but uploading the physical files is fine for a quick Hackathon demo).*

Your custom Python MCP servers will automatically read `token.json` and work perfectly in the cloud without ever needing to open a browser window!
