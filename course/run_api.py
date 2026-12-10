"""course API 서버 실행 스크립트."""
import uvicorn

from app.bootstrap import load_server_address

if __name__ == "__main__":
    host, port = load_server_address()
    uvicorn.run("app.presentation.api:create_app", factory=True, host=host, port=port)
