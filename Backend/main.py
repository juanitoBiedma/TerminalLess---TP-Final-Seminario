from fastapi import FastAPI

app = FastAPI(title="TerminalLess Backend")

@app.get("/health")
def health():
    return {"status": "ok"}