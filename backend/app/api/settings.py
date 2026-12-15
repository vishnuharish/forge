"""Settings API: the models each agent uses, the local server URLs, and model checks."""

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import AGENTS
from ..db import load_runtime_settings, save_runtime_settings
from ..llm.providers import list_available_models, parse_model_spec, test_model

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["settings"])


class SettingsUpdate(BaseModel):
    values: dict[str, str]


class ModelTest(BaseModel):
    model: str


@router.get("/settings")
def get_settings_values():
    return {"agents": list(AGENTS), "values": load_runtime_settings()}


@router.put("/settings")
def put_settings(body: SettingsUpdate):
    for key, value in body.values.items():
        if key.startswith("model."):
            try:
                parse_model_spec(value)
            except ValueError as e:
                raise HTTPException(400, str(e)) from e
    return {"agents": list(AGENTS), "values": save_runtime_settings(body.values)}


@router.get("/models")
async def get_models():
    return await list_available_models(load_runtime_settings())


@router.post("/models/test")
async def post_test_model(body: ModelTest):
    try:
        reply = await test_model(body.model, load_runtime_settings())
        return {"ok": True, "reply": reply}
    # Each provider SDK raises its own errors (auth, connection, unknown model, bad spec);
    # the point of this endpoint is to show any of them to the user instead of a 500.
    except Exception as e:  # noqa: BLE001
        log.info("model test failed for %s: %s: %s", body.model, e.__class__.__name__, e)
        return {"ok": False, "error": f"{e.__class__.__name__}: {e}"[:500]}
