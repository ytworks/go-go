from fastapi import FastAPI

from app.envelope import ok

app = FastAPI(title="go-go")


@app.get("/api/health")
def health() -> dict:
    return ok({"status": "ok"})
