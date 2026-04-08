# Google Cloud Run Deployment Guide (Without Docker)

This document provides step-by-step instructions on how to deploy the AI Hiring Assistant to Google Cloud Run using the **Source-Based Deployment** method. This allows Cloud Run to build the container automatically using Google Cloud Buildpacks without requiring a `Dockerfile`.

## Prerequisites: Google Cloud Shell Editor

This guide assumes you are using the **Google Cloud Shell Editor**, which provides a VS Code-like IDE directly in your browser with all necessary Google Cloud tools (`gcloud`) pre-installed.

1. **Open Cloud Shell Editor**: Go to your Google Cloud Console, click "Activate Cloud Shell" (terminal icon at the top right), and then click **Open Editor**.
2. **Upload Your Code**:
   - In the Cloud Shell Editor, click `File > Upload Folder...` (or drag and drop your project folder).
   - Once uploaded, open a New Terminal (`Terminal > New Terminal`) and navigate into your uploaded project folder:
     ```bash
     cd AI-Hiring-Assistant
     ```
3. **Set your Project Data**: Tell the Cloud Shell which billing project to use:
   ```bash
   gcloud config set project [YOUR_PROJECT_ID]
   ```
4. **Enable APIs**: Ensure the necessary APIs are enabled for your project:
   ```bash
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com
   ```

## 1. Preparing the Codebase

Since Cloud Run Buildpacks will analyze the source code directly, it requires standard entry point configurations:

### Generate `requirements.txt`
While the project uses `uv` for dependency management (via `pyproject.toml` and `uv.lock`), Buildpacks rely natively on `requirements.txt`. Generate a fresh one before deployment:
```bash
uv export --format requirements-txt > requirements.txt
```

### Create a `Procfile`
Cloud Run needs to know the exact command to start the FastAPI server. Create a file named `Procfile` (no file extension) in the root of the repository with the following content:
```text
web: uvicorn hiring_assistant.main:app --host 0.0.0.0 --port $PORT
```

## 2. Managing Environment Variables & Database

Your local setup spins up PostgreSQL using Docker Compose. In the cloud, you will need a separate database service.

1. **Database Setup (AlloyDB)**: Please refer entirely to `Docs/alloydb_setup.md` to create your AlloyDB cluster, user, and public/private IP addresses.
2. **Database URL**: Once set up according to that guide, obtain your Private `DATABASE_URL` string (e.g., `postgresql://postgres:password@<PRIVATE_IP>:5432/hiring_assistant`).
3. **Gemini API Key (Optional)**: If you prefer using an API key instead of Vertex AI's default credentials, have your `GOOGLE_API_KEY` ready.

## 3. Deploying to Cloud Run

Run the following command from the root of your project directory:

```bash
gcloud run deploy hiring-assistant \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars DATABASE_URL="postgresql://user:pass@/dbname",GOOGLE_API_KEY="your-api-key-here"
```

### What happens here?
- `--source .`: Instructs Cloud Build to use Buildpacks to generate a container image directly from your source directory.
- `--allow-unauthenticated`: Makes the endpoint publicly accessible.
- `--set-env-vars`: Injects your production variables. 
  - `DATABASE_URL`: Required for AlloyDB connection.
  - `GOOGLE_API_KEY`: Optional on Google Cloud. If omitted, the app will attempt to use Vertex AI with the service account's default credentials (requires `Vertex AI User` role).

## 4. Notes on Google Workspace Credentials

The app uses `credentials.json` and `token.json` for Gmail and Google Calendar MCP server authentication.

- By deploying with `--source .`, these files will be automatically packaged into the deployment (because they aren't `.gcloudignore`'d) and your agents will have the proper permissions.
- **Production Best Practice**: For enhanced security in a production environment, avoid leaving `token.json` or `credentials.json` in the filesystem. Consider migrating these secrets to **Google Cloud Secret Manager** and reading them directly within your Python scripts.

## 5. Front-End Deployment

The application is now configured to automatically serve the `frontend/` directory directly from the FastAPI backend on the root path `/`. 

This means that when you deploy to Cloud Run, **the frontend is deployed alongside it**. There is no need for a separate static hosting provider.

Because the frontend and backend share the same origin URL on Cloud Run, `frontend/app.js` is set up to use relative endpoints (`const API_BASE = "";`).

You can simply navigate to your Cloud Run URL in a browser and the HireAI UI will load automatically and connect to the correct backend APIs.
