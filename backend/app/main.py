from fastapi import FastAPI

app = FastAPI(title="FinLens AI")


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {
        "status": "ok",
        "service": "FinLens AI",
    }
