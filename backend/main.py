import logging

from fastapi import FastAPI

from app.core.exceptions import register_exception_handlers
from app.routers import invoices, samples

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# The Google library quotes the provider's own error text when it retries. Our rule is to log only
# the error class and status code.
logging.getLogger("google_genai").setLevel(logging.ERROR)


def create_app() -> FastAPI:
    app = FastAPI(title="invoice-schema-starter")
    register_exception_handlers(app)
    app.include_router(invoices.router, prefix="/api/v1")
    app.include_router(samples.router, prefix="/api/v1")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
