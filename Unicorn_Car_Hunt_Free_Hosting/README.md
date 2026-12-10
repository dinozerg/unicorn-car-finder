# Unicorn Car Hunt — Databricks + Render

The student-facing website is hosted on Render; the AI agent, tools, and both kinds of memory run inside an authenticated Databricks App. Neither a Mac nor student accounts are needed. This is a classroom prototype with simulated vehicles. No real personal or financial data should be entered.

## 1. Databricks

1. Create a Lakebase Autoscaling project `unicorn-car-hunt`, branch `production`, database `databricks_postgres`. Verify project and branch IDs and edit the notebook config if different.
2. Import `Unicorn_Car_Hunt_Deploy.ipynb` (Workspace > Import), attach serverless compute, run the setup cells. They discover serving endpoints, create app source files in your workspace folder and test deterministic engine. Check that both chosen endpoints exist and are READY. The training defaults are Claude Sonnet 4.6 and GTE Large EN (1024 dimensions). If the embedding model changes, check its dimensions before editing config. A different vector size requires a new memory index/schema.
3. Compute > Apps (or app switcher > Databricks Apps) > Create custom app `unicorn-car-hunt`. Select Medium. Add resources: serving endpoint key `model` with CAN QUERY; embedding endpoint key `embedding` with CAN QUERY; Lakebase database resource key `postgres` with CAN CONNECT AND CREATE. Verify the app service principal can create and use PostgreSQL schema/tables. Use the existing unicorn_memory schema for the store and checkpointer. The gateway service principal is separate and needs no database permission.
4. Deploy using the source path printed by the notebook. Wait for app status Running and open the authenticated URL. Test a profile and new-thread recall. Inspect logs if startup fails. Keep App authorization (not user authorization), and restrict app access.
5. Optional MLflow: create a workspace experiment, grant the app SP CAN EDIT on it, add the experiment resource under key `experiment`, then add `- name: MLFLOW_EXPERIMENT_ID` and `valueFrom: experiment` to the app.yaml env list and redeploy. Without this, tracing is not enabled. If an experiment is not needed tonight, skip it. Optional UC: the SQL in `native/uc_tools.sql` is provided as a later integration; use the matching inventory table with appropriate schema, table, function and warehouse permissions, then set UNICORN_USE_UC=true and CATALOG_NAME/SCHEMA_NAME. The local Python tools work without UC or SQL compute.
6. Create a separate workspace service principal `unicorn-gateway` in Settings > Identity and access > Service principals (or Account Console), assign it to the workspace, grant it CAN USE on the app, and create an OAuth secret. Do not grant workspace admin, model, or database permissions to the gateway SP. Do not share the secret in chat or commit it to GitHub. Databricks docs: https://docs.databricks.com/aws/en/dev-tools/databricks-apps/connect-local and https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m .

## 2. Render (public URL, no student accounts)

1. Push the contents of this directory (not the enclosing folder) to `dinozerg/unicorn-car-finder` or another private repo. All code is credential-free; do not commit secrets or Databricks export outputs containing credentials. Sign in to https://dashboard.render.com/ with GitHub.
2. New > Web Service > choose repo. Name `unicorn-car-hunt`, Root Directory `gateway`, Python, Build Command `pip install -r requirements.txt`, Start Command `uvicorn gateway:app --host 0.0.0.0 --port $PORT`, instance Free ($0 within included quotas). Health Check Path `/healthz`. Or use New > Blueprint with the root `render.yaml`.
3. Add environment variables (secret values only in Render dashboard):
   - `UNICORN_APP_URL`: exact deployed app origin, e.g. `https://<app>-<id>.aws.databricksapps.com`, no path.
   - `DATABRICKS_HOST`: exact workspace origin, not app URL.
   - `DATABRICKS_CLIENT_ID`: separate gateway service principal's client ID.
   - `DATABRICKS_CLIENT_SECRET`: its OAuth secret.
   - `DATABRICKS_AUTH_TYPE`: `oauth-m2m`.
4. Deploy. Open the actual assigned `onrender.com` URL in an incognito window and on a phone. The app should say Connected • Lakebase memory. Test a profile, then change budget, then new thread. In another incognito session check that the profile is empty. Check `/api/health` for authenticated backend status. If 503, check app URL, OAuth credential, CAN USE, and backend app logs. `/healthz` only checks Render process health, not backend readiness.
5. Use the actual URL for the slide 9 QR code, not the Databricks app URL. No student account or laptop tunnel needed. Test with cellular data. Public URL remains stable across ordinary redeploys of the same Render service. The backend still needs an active Databricks workspace/app. Render Free sleeps after 15 minutes without traffic and can take about a minute to wake. Open the actual app and test a request shortly before class. Avoid adding payment details if you want to avoid Render bandwidth/build overage charges; quota exhaustion can suspend service. Databricks usage is separate.

## 3. Validation and limitations

- From native directory, `python -m unittest -v test_engine`. Local test results are in `test-results.txt` at root. The live cloud app still needs end-to-end tests; local mock tests cannot validate actual OAuth, package install, model and Lakebase access.
- Based on the supplied training's `Classroom-Setup-Lakebase-Memory.py` generated app and notebook B3/B4: `ChatDatabricks`, `AsyncCheckpointSaver`, `AsyncDatabricksStore`, `StateGraph`, `MessagesState`, `ToolNode`, scoped `thread_id` and `user_id`. The generated app's sync memory-tool bodies were adapted to async calls; pools are shared over app lifetime; the car scoring, gateway and UI are new. Requirements preserve lab's key pinned versions. No conference data or setup dependencies.
- Signed anonymous session cookie (24h), per-user turn cap 15, total 400, simultaneous 8, gateway 180 requests/minute. These are classroom safeguards, not production distributed controls or a hard cost cap. Limits reset on process restart. A temporary signing key is generated at startup; to retain anonymous identities across backend restarts, store a strong secret in a Databricks secret resource and map it to `UNICORN_SESSION_SECRET`. The new-thread action retains memory; new-buyer creates a separate identity, not a deletion. Use fictional inputs, restrict trace access, and delete the classroom memory project after demo if no longer needed.
- No live inventory, no consumer-credit eligibility model, no verified affordability or purchase advice. No tax, insurance or repair costs. Paid hosting does not eliminate trial quotas, model limits, or startup failures.

## Classroom dashboard

Render serves the public classroom view at `/dashboard`. It fetches the fixed
read-only native `/api/classroom` endpoint using the gateway service identity.
The public page shows live aggregate counts and labeled fictional examples. A buyer can publish a searchable first name and separately opt in to displaying their fictional profile and finances. Clearing the name withdraws the listing.
Chat messages, memory notes and raw buyer identifiers stay outside this view.

### Direct presenter access

Open `/presenter` on the authenticated Databricks App. Set
`UNICORN_PRESENTER_IDS` in the native app configuration to the space-separated
Databricks user identifiers of the human presenters (the full
`X-Forwarded-User` values). The default empty list denies access.
Use the existing Databricks Apps reverse proxy as the sole ingress to the
native server. It supplies the authenticated identity. Keep the gateway
service principal out of the list. Render exposes only its student route allowlist.

Refresh reads the current, unexpired structured buyer records in one Lakebase
SELECT and applies the existing Python engine to the simulated Outback.
Fit sorting breaks ties by the number of known criteria. Financial readiness
sorting places buyers with confirmed funding first and known shortfalls last.
All displayed update times are UTC. Expand a buyer label to inspect its
validated fields. Counts cover all saved profiles in the configured memory schema.

Before deploying over an existing app, compare its current source with this
checkout and set the presenter IDs in the chosen deployment source.
The notebook embeds a copy of the native files and writes into the workspace
source directory. For live acceptance, compare dashboard totals with the count
of active structured profiles in Lakebase, check model-serving traffic across
isolated refreshes, and verify presenter and student access with separate identities.

### Connecting the CarGurus dashboard source

The dashboard source switch accepts a licensed CarGurus inventory export through a server-side adapter. Configure `CARGURUS_FEED_URL` on the native Databricks App with the HTTPS address of the authorized export or a service that translates it into the format below. For bearer authentication, bind a secret to `CARGURUS_FEED_TOKEN`. These are application settings, not public CarGurus API endpoints.

The JSON object contains an ISO 8601 `updated_at` with timezone and a `listings` array of active vehicles. Each listing needs a display `name`, a positive integer USD `price`, and an HTTPS CarGurus listing `url`. Optional fields are `miles`, `drive`, `seats`, `cargo`, `body`, `transmission`, `mpg`, and `fuel` using the engine's normalized values. Publish an empty array when the lot is empty. Exports over 48 hours old display a stale-feed message. Switching the dashboard source preserves the buyer lookup. Classroom sales and chat tools continue to use the synthetic catalog.

Presenters can also open **Record a listing or import a screenshot** in the CarGurus view. Review the extracted facts, observation date and source link before saving each vehicle. For repeat sightings, choose the existing vehicle record. Mark a vehicle **Sold** only when confirmed, or **No longer available** for a removed listing. Lakebase retains the observations and the dashboard ranks only records whose latest status is Listed. A missed sighting does not change availability.

### Signup availability

The join screen checks the native app through the gateway’s `/api/connection` endpoint. When Databricks reports stopped compute, the production gateway requests the **Start Unicorn Car Finder on demand** job. The job checks the app state again and starts only `unicorn-car-hunt`. The gateway has `CAN_MANAGE_RUN` on this job and `CAN_USE` on the app. The job runs on demand and accepts no application name from the browser. [Recovery notebook](ops/start_demo.py)

For a separate deployment, import the recovery notebook, create a single-task job under an identity authorized to start the app, grant the gateway permission to run that job, and set `UNICORN_RECOVERY_JOB_ID` on the gateway. An empty value disables recovery requests. The app must still have compute quota available. [Databricks Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
