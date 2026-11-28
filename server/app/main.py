from fastapi import FastAPI

app = FastAPI(title="reach")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
