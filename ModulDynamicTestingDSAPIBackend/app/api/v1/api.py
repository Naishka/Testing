from fastapi import APIRouter
from app.api.v1.endpoints import dataset_api
from app.api.v1.endpoints import ecoassistant_api, configurations

from app.api.v1.endpoints import pipeline_api, typo_api, generation_settings_api, static_metrics_api

api_router = APIRouter()
api_router.include_router(ecoassistant_api.router, prefix="/ecoassistant", tags=["EcoAssistant"])
api_router.include_router(dataset_api.router, prefix="/pipeline_testing/datasets", tags=["Labeled Datasets"])
api_router.include_router(pipeline_api.router, prefix="/pipeline_testing", tags=["Pipeline Testing"])
api_router.include_router(typo_api.router, prefix="/pipeline_testing/object_typos", tags=["Object Typos"])
api_router.include_router(generation_settings_api.router, prefix="/pipeline_testing/generation_settings", tags=["Generation Settings"])
api_router.include_router(static_metrics_api.router, prefix="/static_testing", tags=["Static Testing"])

api_router.include_router(configurations.router, tags=["Launch configurations"])
