import uvicorn
import os

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    reload = not os.getenv("RAILWAY_ENVIRONMENT")  # reload только локально
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=reload)
