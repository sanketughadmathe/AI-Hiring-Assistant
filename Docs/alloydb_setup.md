# AlloyDB Setup Guide — AI Hiring Assistant

> Step-by-step guide to provision and configure AlloyDB for the AI Hiring Assistant.

---

## 1. Create the AlloyDB Cluster

Go to: [AlloyDB Console](https://console.cloud.google.com/alloydb/clusters)

### Cluster Configuration

| Field | Value |
|-------|-------|
| **Cluster ID** | `hiring-assistant-cluster` |
| **Password** | *Your choice* — **save it**, you'll need it for `DATABASE_URL` |
| **IAM database user** | ✅ Enable (`sanketughadmathe@gmail.com`) |
| **Database version** | `PostgreSQL-18 compatible` |
| **Region** | `us-east4 (Northern Virginia)` |

> [!IMPORTANT]
> Remember the password — it becomes your `postgres` user password in the connection string.

---

## 2. Configure the Primary Instance

### Instance Settings

| Field | Value | Notes |
|-------|-------|-------|
| **Instance ID** | `hiring-assistant-primary` | Lowercase, hyphens allowed |
| **Zonal availability** | **Single zone** | Hackathon — saves cost, no HA needed |
| **Machine series** | `N2` | Default |
| **Machine type** | Smallest available (ideally 2 vCPU / 16 GB) | 8 vCPU / 64 GB works if that's the minimum |

### Connectivity

| Field | Value | Notes |
|-------|-------|-------|
| **Private IP** | ✅ Enabled (always on) | Cloud Run connects via private IP |
| **Private connection method** | **Private Services Access (PSA)** | Simpler — single VPC |
| **Network** | `default` | |
| **Allocated IP range** | `Automatic` | |
| **Network setup confirmation** | ✅ Accept | One-time VPC peering (~1-2 min) |
| **Public IP** | ✅ **Enable** | Required for local development |
| **Outbound public IP** | ❌ Don't enable | Not needed |

### Authorized External Networks (appears when Public IP is enabled)

When you enable Public IP, you'll be asked:
> *"Enter a range with a mask size between /0 and /32 bits."*

Enter: **`0.0.0.0/0`**

| Option | Value | When to use |
|--------|-------|-------------|
| **Allow all IPs (dev)** | `0.0.0.0/0` | ✅ Use this now for hackathon development |
| **Your specific IPv4** | `<YOUR_IP>/32` | More secure — run `curl -4 ifconfig.me` to find your IP |

> [!TIP]
> For hackathon speed, just use `0.0.0.0/0`. You can tighten it later or remove it entirely when deploying to Cloud Run (which uses Private IP).

### Network Security

| Field | Value |
|-------|-------|
| **SSL mode** | ✅ **Require SSL encryption (default)** |

> [!WARNING]
> Do **NOT** select "Enforce mTLS via AlloyDB connectors" — this forces use of the Cloud SQL Python Connector SDK, which we don't use. We connect directly via `DATABASE_URL`.

> [!WARNING]
> Do **NOT** select "Allow unencrypted connections" — unnecessary security risk.

---

## 3. Wait for Provisioning

The cluster + instance takes **5–10 minutes** to provision. You can monitor progress in the AlloyDB console.

> [!CAUTION]
> Do **not** refresh the page or close the tab during provisioning. This can leave you with a partially-provisioned "ghost" instance.

---

## 4. Post-Creation Setup

Once the instance shows **Ready** status:

### 4.1 — Copy the Public IP

1. Go to your AlloyDB instance → **Connectivity Configuration**
2. Copy the **Public IP Address** (e.g., `34.xxx.xxx.xxx`)
3. Note the **Port** (default: `5432`)

### 4.2 — Create the Database

Connect via `psql` or AlloyDB Studio:

```bash
# Via psql (replace PUBLIC_IP and PASSWORD)
psql "host=<PUBLIC_IP> port=5432 user=postgres password=<PASSWORD> dbname=postgres sslmode=require"
```

Then run:

```sql
CREATE DATABASE hiring_assistant;
```

### 4.3 — Run Schema Migration

Connect to the new database and run the migration:

```bash
# Connect to hiring_assistant database
psql "host=<PUBLIC_IP> port=5432 user=postgres password=<PASSWORD> dbname=hiring_assistant sslmode=require"
```

Then paste the contents of [`src/hiring_assistant/db/migrations/001_initial_schema.sql`](../src/hiring_assistant/db/migrations/001_initial_schema.sql)

Or run it directly:

```bash
psql "host=<PUBLIC_IP> port=5432 user=postgres password=<PASSWORD> dbname=hiring_assistant sslmode=require" \
  -f src/hiring_assistant/db/migrations/001_initial_schema.sql
```

### 4.4 — Update Your `.env` File

```bash
cp .env.example .env
```

Edit `.env`:

```env
DATABASE_URL=postgresql://postgres:<PASSWORD>@<PUBLIC_IP>:5432/hiring_assistant
GOOGLE_API_KEY=<your-gemini-api-key>
GCP_PROJECT_ID=<your-project-id>
GCP_REGION=us-east4
```

### 4.5 — Verify Connectivity

```bash
# Start the dev server
uv run uvicorn hiring_assistant.main:app --reload --host 0.0.0.0 --port 8080
or
PYTHONPATH=src uv run uvicorn hiring_assistant.main:app --reload --host 0.0.0.0 --port 8080
```

Check: `http://localhost:8080/health` should return `{"status": "healthy"}`.

### 4.6 — Seed Sample Data

```bash
uv run python -m hiring_assistant.db.seed
```

---

## 5. IAM Permissions (for Cloud Run)

Before deploying to Cloud Run, grant the required roles:

```bash
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format="value(projectNumber)")

# AlloyDB Client role for Cloud Run service account
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/alloydb.client"

# Vertex AI User role for AlloyDB service agent (if using in-DB AI features)
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:service-$PROJECT_NUMBER@gcp-sa-alloydb.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"
```

---

## 6. Cloud Run Deployment — Switch to Private IP

When deploying to Cloud Run:

1. Copy the **Private IP** from AlloyDB instance (not the Public IP)
2. Update `DATABASE_URL` to use the Private IP
3. Deploy with VPC egress:

```bash
gcloud beta run deploy hiring-assistant \
  --source . \
  --region=us-east4 \
  --network=default \
  --subnet=default \
  --allow-unauthenticated \
  --vpc-egress=all-traffic \
  --set-env-vars DATABASE_URL=postgresql://postgres:<PASSWORD>@<PRIVATE_IP>:5432/hiring_assistant,GOOGLE_API_KEY=<KEY>
```

4. Remove `0.0.0.0/0` from AlloyDB Authorized Networks
5. Optionally disable Public IP entirely

---

## Quick Reference

| What | Value |
|------|-------|
| Region | `us-east4` |
| Cluster | `hiring-assistant-cluster` |
| Instance | `hiring-assistant-primary` |
| Database | `hiring_assistant` |
| User | `postgres` |
| Port | `5432` |
| Connection (dev) | `postgresql://postgres:PASSWORD@PUBLIC_IP:5432/hiring_assistant` |
| Connection (prod) | `postgresql://postgres:PASSWORD@PRIVATE_IP:5432/hiring_assistant` |
