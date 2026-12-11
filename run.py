"""Convenience launcher for StudyMate AI (local & cloud deployment)."""

import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    reload_flag = os.getenv("STUDYMATE_RELOAD", "false").lower() == "true"
    uvicorn.run("backend.app:app", host=host, port=port, reload=reload_flag)
