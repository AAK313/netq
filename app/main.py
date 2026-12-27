import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Literal

import mlflow
import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from mlflow import MlflowClient
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

MODEL = "netq-drop"
log = logging.getLogger("uvicorn.error")
state = {}

REQUESTS = Counter("http_requests_total", "Requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Latency", ["path"])

if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    provider = TracerProvider(resource=Resource.create({"service.name": "netq-api"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)


def load_model():
    mlflow.set_tracking_uri(os.environ["MLFLOW_TRACKING_URI"])
    mv = MlflowClient().get_model_version_by_alias(MODEL, "champion")
    state["model"] = mlflow.sklearn.load_model(f"models:/{MODEL}/{mv.version}")
    state["stats"] = mlflow.artifacts.load_dict(f"runs:/{mv.run_id}/stats.json")
    state["version"] = mv.version


@asynccontextmanager
async def lifespan(_app):
    try:
        load_model()
    except Exception:
        # Crash so Kubernetes restarts us; never serve without a model.
        log.exception("Could not load the model from the registry")
        raise
    yield


app = FastAPI(title="Network Quality Insights", lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        path = request.url.path
        if path in ("/predict", "/stats"):
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(path).observe(time.perf_counter() - start)


class Session(BaseModel):
    region: Literal["cairo", "alex", "delta", "upper"]
    operator: Literal["op_a", "op_b", "op_c"]
    latency_ms: float = Field(ge=0, le=10_000)
    throughput: float = Field(ge=0, le=10_000)


@app.post("/predict")
def predict(session: Session):
    with tracer.start_as_current_span("model.predict") as span:
        row = pd.DataFrame([session.model_dump()])
        p = float(state["model"].predict_proba(row)[0, 1])
        span.set_attribute("model.version", str(state["version"]))
        span.set_attribute("model.probability", p)
    return {"drop_probability": p, "dropped": p >= 0.5,
            "model_version": state["version"]}


@app.get("/stats")
def stats():
    return {"model_version": state["version"], **state["stats"]}


@app.get("/health")
def health():
    if "model" not in state:
        raise HTTPException(503, "model not loaded")
    return {"status": "ok", "model_version": state["version"]}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
