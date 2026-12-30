from fastapi import FastAPI

from app.api import auth, routes

app = FastAPI(title="Análise de thumbnails e títulos")
app.include_router(auth.router, prefix="/api")
app.include_router(routes.router, prefix="/api")


@app.get("/health")
def health():
    return {"ok": True}
