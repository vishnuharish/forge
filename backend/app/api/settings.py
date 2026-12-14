from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import AGENTS
from ..db import load_runtime_settings, save_runtime_settings
from ..llm.providers import list_available_models, parse_model_spec, test_model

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
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{e.__class__.__name__}: {e}"[:500]}
