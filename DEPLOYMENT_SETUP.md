# Deployment Setup Guide

This guide explains how to configure the GitHub secrets required to deploy the frontend and backend to production.

## Overview

The OpenAg-DB application consists of:
- **Backend**: FastAPI application deployed to Google Cloud Run
- **Frontend**: React application deployed to GitHub Pages

The frontend needs to know the backend's URL, and the backend needs to allow requests from the frontend's URL.

## Required GitHub Secrets

To set up secrets, go to your repository's **Settings → Secrets and variables → Actions**.

### Backend Deployment Secrets

These secrets are required for the `.github/workflows/deploy-cloud-run.yml` workflow:

| Secret Name | Description | Example Value |
|------------|-------------|---------------|
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Workload identity provider for GCP authentication | `projects/123456789/locations/global/workloadIdentityPools/github/providers/github-provider` |
| `GCP_SERVICE_ACCOUNT` | Service account email for deployment | `github-actions@your-project.iam.gserviceaccount.com` |
| `GCP_PROJECT_ID` | Google Cloud project ID | `your-gcp-project-id` |
| `GCP_ARTIFACT_REPOSITORY` | Artifact Registry repository name | `openagdb` |
| `ALLOWED_ORIGINS` | (Optional) Comma-separated CORS origins. Defaults to GitHub Pages + localhost. | `https://adam133.github.io,https://custom-domain.com` |

**Note**: The Databricks credentials (`databricks-token` and `databricks-host`) should be stored in Google Cloud Secret Manager, not GitHub Secrets. The deployment workflow references them from Secret Manager.

### Frontend Deployment Secrets

These secrets are required for the `.github/workflows/deploy-frontend.yml` workflow:

| Secret Name | Description | How to Get It |
|------------|-------------|---------------|
| `BACKEND_API_URL` | The Cloud Run service URL | Get from Cloud Run console or deployment output |

## Step-by-Step Setup

### Step 1: Get the Cloud Run Backend URL

After deploying the backend to Cloud Run, you need to get the service URL:

#### Option A: From Cloud Run Console
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Navigate to **Cloud Run** → **Services**
3. Click on the `openagdb-api` service
4. Copy the URL shown at the top (e.g., `https://openagdb-api-abc123-uc.a.run.app`)

#### Option B: From GitHub Actions
1. Go to your repository's **Actions** tab
2. Find the most recent "Deploy Backend to Cloud Run" workflow run
3. Look for the deployment output which includes the service URL

#### Option C: Using gcloud CLI
```bash
gcloud run services describe openagdb-api \
  --region=us-central1 \
  --format='value(status.url)'
```

### Step 2: Set the BACKEND_API_URL Secret

1. Go to your repository's **Settings → Secrets and variables → Actions**
2. Click **New repository secret**
3. Name: `BACKEND_API_URL`
4. Value: The Cloud Run URL from Step 1 (e.g., `https://openagdb-api-abc123-uc.a.run.app`)
5. Click **Add secret**

### Step 3: Update ALLOWED_ORIGINS Secret (Optional)

The backend now includes `https://adam133.github.io` in the default allowed origins, so this step is optional. However, if you need to customize the allowed origins:

1. In repository **Settings → Secrets and variables → Actions**
2. Find or create the `ALLOWED_ORIGINS` secret
3. Click the **Update** (or **New repository secret**) button
4. Set the value to your desired origins (e.g., `https://adam133.github.io`)
5. If you need multiple origins (e.g., for local development), separate them with commas:
   ```
   https://adam133.github.io,http://localhost:5173
   ```
6. Click **Update secret** (or **Add secret**)

### Step 4: Redeploy Backend (if needed)

If you updated the `ALLOWED_ORIGINS` secret, you need to redeploy the backend:

1. Go to the **Actions** tab
2. Select the "Deploy Backend to Cloud Run" workflow
3. Click **Run workflow**
4. Select the `main` branch
5. Click **Run workflow**

This will update the backend with the new CORS settings.

### Step 5: Deploy Frontend

Now deploy the frontend to GitHub Pages:

1. Go to the **Actions** tab
2. Select the "Deploy Frontend to GitHub Pages" workflow
3. Click **Run workflow**
4. Select the `main` branch
5. Click **Run workflow**

The frontend will build with the `VITE_API_URL` environment variable set to your backend URL.

### Step 6: Verify the Integration

1. Visit your frontend at `https://adam133.github.io/equipment-testing/`
2. Open the browser's Developer Console (F12)
3. Go to the **Network** tab
4. Refresh the page
5. You should see API requests to your Cloud Run backend URL
6. Check that data is loading (if Unity Catalog is configured with data)

## Troubleshooting

### Frontend shows "No equipment found"

This could be due to:
- Empty database (Unity Catalog tables have no data yet)
- Backend cannot connect to Unity Catalog (check Databricks credentials)
- API calls are failing (check browser console for errors)

### CORS Errors in Browser Console

```
Access to fetch at 'https://...' from origin 'https://adam133.github.io' has been blocked by CORS policy
```

**Solution**: 
1. The default CORS configuration now includes `https://adam133.github.io`, so this should work out of the box
2. If you still see CORS errors after deployment, verify the backend is using the latest code
3. If you've customized `ALLOWED_ORIGINS`, verify it includes `https://adam133.github.io`
4. Redeploy the backend to apply the latest configuration

### Frontend still uses localhost:8000

This means the frontend was built without the `VITE_API_URL` environment variable:

**Solution**:
1. Verify the `BACKEND_API_URL` secret is set correctly
2. Redeploy the frontend (Step 5 above)

### Backend deployment fails

Common issues:
- GCP credentials not configured correctly
- Workload identity federation not set up
- Service account lacks required permissions

**Solution**: Review the [Google Cloud Run documentation](https://cloud.google.com/run/docs/deploying) and ensure your GCP project is configured correctly.

## Local Development

For local development, you don't need to set these secrets. The defaults work:

```bash
# Backend (defaults to port 8000)
uv run openagdb-api

# Frontend (defaults to http://localhost:8000 for API)
cd src/frontend
npm install
npm run dev
```

To test with the production backend locally:

```bash
cd src/frontend
echo "VITE_API_URL=https://your-cloud-run-url.run.app" > .env
npm run dev
```

## Security Notes

- **Never commit secrets to the repository**
- The backend API is publicly accessible (unauthenticated)
- CORS restricts which web origins can call the API
- Unity Catalog credentials are stored in Google Cloud Secret Manager
- GitHub Secrets are encrypted and only accessible to workflows

## Next Steps

After completing this setup:
- ✅ Frontend is deployed to GitHub Pages
- ✅ Backend is deployed to Google Cloud Run  
- ✅ Frontend can call the backend API
- ✅ CORS is configured correctly

You can now:
- Add data to Unity Catalog tables
- Run scrapers to populate the database
- Monitor API usage in Cloud Run logs
- Update the frontend or backend by pushing to the `main` branch
