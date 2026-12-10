# Databricks notebook source
from databricks.sdk import WorkspaceClient

client = WorkspaceClient()
app_name = "unicorn-car-hunt"
app = client.apps.get(app_name)
state = app.compute_status.state.value
if state == "STOPPED":
    client.apps.start(app_name).result()
elif state not in {"ACTIVE", "STARTING"}:
    raise RuntimeError(f"App cannot start from compute state {state}")
print(f"Recovery check completed for {app_name}. Initial compute state: {state}")
