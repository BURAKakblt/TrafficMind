"""B01 için en küçük FastAPI uygulama sınırı."""

from fastapi import FastAPI


app = FastAPI(title="TrafficMind API", version="0.1.0")


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Uygulama iskeletinin çalıştığını bildirir; simülasyon başlatmaz."""
    return {"status": "ok", "stage": "B01"}
