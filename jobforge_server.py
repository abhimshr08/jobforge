import uvicorn
import sys
import os
sys.path.insert(0, '/Users/abhishekmishra/jobforge')

# Minimal FastAPI app
from fastapi import FastAPI
app = FastAPI()

@app.get("/")
def root():
    return {"message": "JobForge API is running"}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8799)
