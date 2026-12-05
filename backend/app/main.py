
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool

from .schemas import (
    CodeRequest,
    TestRequest,
    ReviewResponse,
    FixResponse
)

from .analyzer import analyze_python, run_ruff
from .llm import ai_review, ai_fix, OLLAMA_MODEL
from .sandbox import docker_test


app = FastAPI(
    title="AI Autonomous Code Review Agent",
    version="1.0.0"
)


# ---------------- CORS CONFIGURATION ----------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://codepilot-ai-frontend-900g.onrender.com"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ---------------- HOME API ----------------

@app.get("/")
def home():
    return {
        "message": "AI Autonomous Code Review Agent is running!",
        "status": "success"
    }


# ---------------- HEALTH API ----------------

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "model": OLLAMA_MODEL
    }


# ---------------- CODE REVIEW API ----------------

@app.post("/api/review", response_model=ReviewResponse)
async def review_code(request: CodeRequest):

    code = request.code

    # Step 1: Analyze Python code
    findings, syntax_valid = analyze_python(code)

    # Step 2: Run Ruff analysis
    try:
        ruff_findings, ruff_available = await run_in_threadpool(
            run_ruff, code
        )
        findings.extend(ruff_findings)

    except Exception:
        ruff_available = False

    # Step 3: Prepare summary
    if not syntax_valid:
        summary = "Python syntax errors were detected. Fix them before running the code."
    elif findings:
        summary = f"Code analysis completed. Found {len(findings)} potential issues."
    else:
        summary = "Code analysis completed. No issues detected by the available static checks."

    # Step 4: Ask Ollama for AI review
    ai_result = None

    try:
        ai_result = await ai_review(code)

    except Exception as error:
        summary += " Ollama AI review is currently unavailable."

    # Step 5: Return results
    return ReviewResponse(
        findings=findings,
        summary=summary,
        syntax_valid=syntax_valid,
        ruff_available=ruff_available,
        ai_review=ai_result
    )


# ---------------- AI CODE FIX API ----------------

@app.post("/api/fix", response_model=FixResponse)
async def fix_code(request: CodeRequest):

    code = request.code

    # Step 1: Analyze code
    findings, syntax_valid = analyze_python(code)

    # Step 2: Get Ruff findings
    try:
        ruff_findings, _ = await run_in_threadpool(
            run_ruff, code
        )
        findings.extend(ruff_findings)

    except Exception:
        pass

    # Step 3: Ask Ollama to fix the code
    try:
        result = await ai_fix(code, findings)

        return FixResponse(
            fixed_code=result["fixed_code"],
            explanation=result.get(
                "explanation",
                "AI-generated code correction."
            ),
            changes=result.get("changes", []),
            model_used=OLLAMA_MODEL
        )

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"AI code fixing failed. Check Ollama: {str(error)}"
        )


# ---------------- DOCKER TEST API ----------------

@app.post("/api/run-tests")
async def run_tests(request: TestRequest):

    try:
        result = await run_in_threadpool(
            docker_test,
            request.code,
            request.tests
        )

        return result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Docker testing failed: {str(error)}"
        )
