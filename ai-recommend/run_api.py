"""ai-recommend-service API 서버 실행 스크립트."""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.presentation.api:create_app",
        factory=True,
        host="0.0.0.0",
        port=int(os.getenv("APP_PORT", "8000")),
    )
