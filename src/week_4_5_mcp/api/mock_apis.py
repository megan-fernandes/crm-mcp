from fastapi import FastAPI

from week_4_5_mcp.api.acme_crm import app as acme_app
from week_4_5_mcp.api.legacy_crm import app as legacy_app

app = FastAPI(title="Mock CRMs")

app.mount("/acme", acme_app)
app.mount("/legacy", legacy_app)
