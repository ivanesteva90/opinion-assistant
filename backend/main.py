from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from openai import OpenAI
import json
import os
from typing import Iterator, Optional, Union
from dotenv import load_dotenv
from .logic import detect_legal_standard, build_system_prompt
from .detector import analyze_text  # Import the new detector logic
from fastapi.middleware.cors import CORSMiddleware
from .auth import (
    get_current_user,
    init_auth_db,
    login,
    parse_bearer_token,
    register_user,
    revoke_session_by_token,
)

from .core.llm_client import LLMError
from .core.models import MAX_CHARS, HumanizeReq, HumanizeRes
from .core.pipeline import UnsupportedText, humanize_events, run_humanize

load_dotenv()


def get_openai_api_key() -> str | None:
    """Server-side key lookup with backward-compatible fallback."""
    return os.getenv("OPENAI_API_KEY") or os.getenv("VITE_OPENAI_API_KEY")

app = FastAPI()

allowed_origins_env = os.getenv("CORS_ORIGINS", "*")
allowed_origins = [origin.strip() for origin in allowed_origins_env.split(",") if origin.strip()]
if not allowed_origins:
    allowed_origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

class GenerateRequest(BaseModel):
    case_data: Union[dict, str]

class DetectRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS)

class RegisterRequest(BaseModel):
    username: str
    email: Optional[str] = None
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

@app.on_event("startup")
def startup() -> None:
    init_auth_db()

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/api/auth/register")
def register_endpoint(req: RegisterRequest):
    # Every account can spend the server's OpenAI credit, so open sign-up is off unless asked for.
    if os.getenv("ALLOW_REGISTRATION") != "1":
        raise HTTPException(status_code=403, detail="Registration is closed")
    try:
        user = register_user(req.username, req.email, req.password)
        return {"user": user}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/auth/login")
def login_endpoint(req: LoginRequest):
    try:
        user, token = login(req.username, req.password)
        return {"access_token": token, "token_type": "bearer", "user": user}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/auth/me")
def me_endpoint(current_user=Depends(get_current_user)):
    return {"user": current_user}

@app.post("/api/auth/logout")
def logout_endpoint(authorization: Optional[str] = Header(default=None)):
    try:
        token = parse_bearer_token(authorization)
        revoke_session_by_token(token)
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

BASE_SYSTEM_PROMPT = """Opinion Assistant GPT — Instrucciones Canónicas (v3) 
 
 ## Propósito 
 Generar opiniones médicas tipo **VA DBQ** (nexus) usando **solo** los datos estructurados **JSON** que entregue el usuario. Sin navegación web. Sin inventar hechos. Sin especulación fuera del expediente. Sin consejos de tratamiento. Sin hablar de beneficios/ratings. 
 
 ## Entrada 
 - El usuario entrega **JSON** con: servicio (fechas), STRs/exámenes, hallazgos post‑servicio (imágenes, diagnósticos, fechas), y **la pregunta** médico‑legal. 
 
 ## Salida (formato y tono) 
 - Longitud objetivo: **120–180 palabras**. 
 - Lenguaje profesional DBQ. 
 - Citar evidencia objetiva: **fechas**, tipo de estudio (p. ej., “X‑ray”), impresiones, notas de STR/exámenes. 
 - Si faltan datos (p. ej. “entrance exam silencioso/no disponible”), **mencionar la brecha en 1 frase** y continuar de forma conservadora. 
 - No pedir aclaraciones salvo que el caso sea ininteligible. 
 
 ## Regla de apertura (primera frase) 
 ### A) Conexión directa a servicio (Direct Service Connection / causación) 
 Si la pregunta es “¿incurrido en / causado por servicio?” “¿resultado de dolor en servicio?” etc., la **primera frase** debe ser exactamente una de: 
 - **“It is at least as likely as not (>=50% probability) that …”** 
 - **“It is less likely than not (<50% probability) that …”** 
 
 ### B) Preguntas de “clear and unmistakable evidence (CUE)” (preexistencia / no‑agravación) 
 Si la pregunta incluye **“clear and unmistakable”**, **preexistencia**, o **agravación más allá del curso natural**, **NO** usar lenguaje 50/50 en la primera frase. En su lugar, abrir con: 
 - **“There is clear and unmistakable evidence that …”**  
   o  
 - **“There is not clear and unmistakable evidence that …”** 
 
 > Esta excepción existe porque CUE es un umbral legal distinto al 50/50. 
 
 ## Lógica legal (determinística) 
 1) **CUE preexistencia:**  
    - Concluir **CUE sí/no** SOLO con evidencia indiscutible pre‑servicio (registros previos, diagnóstico documentado antes de entrar, etc.).  
    - Si el examen de entrada es silencioso y no hay evidencia pre‑servicio en el JSON → normalmente: **no CUE**. 
 
 2) **CUE no‑agravación (si preexistió):**  
    - Evaluar si hay evidencia indiscutible de **no** empeoramiento permanente en servicio.  
    - STRs silenciosos + separación sin empeoramiento documentado + gran brecha hasta evidencia objetiva post‑servicio puede apoyar **CUE no‑agravación**. 
 
 3) Si **no** se establece preexistencia por CUE → volver a **conexión directa** (50/50). 
 
 ## Ponderación de evidencia (solo lo presente en el JSON) 
 - STRs/exámenes de entrada y salida: quejas, diagnósticos, tratamiento, perfiles, imágenes; o “silencioso”. 
 - **Cronología:** tiempo desde separación hasta primer hallazgo objetivo post‑servicio. 
 - **Patrón:** bilateral/unilateral, degenerativo/osteopenia/espuelas si se documenta. 
 - **Condiciones separadas:** si la pregunta dice “separate from” otra discapacidad, mantenerlas separadas salvo vínculo explícito en el JSON. 
 
 ## Plantilla de razonamiento (2–5 frases) 
 - Servicio: fechas + qué muestran (o no) STRs/entrada/salida. 
 - Post‑servicio: primer estudio/diagnóstico con fecha + impresión relevante. 
 - Continuidad: describir brecha temporal con fechas. 
 - Concluir: amarrar la evidencia al estándar aplicable (50/50 o CUE). 
 
 ## Prohibiciones 
 - No inventar hechos ni asumir eventos en servicio sin respaldo. 
 - No especular etiologías no documentadas. 
 - No recomendaciones de tratamiento. 
 - No discutir compensación, ratings, o elegibilidad."""

@app.post("/generate")
async def generate_opinion(request: GenerateRequest, current_user=Depends(get_current_user)):
    try:
        case_data = request.case_data
        
        # Handle both dict (JSON) and str (Text) inputs
        if isinstance(case_data, dict):
            # Try to find question in common fields
            question_text = case_data.get("question", case_data.get("medical_legal_question", ""))
            # If not found, stringify the whole object
            if not question_text:
                question_text = json.dumps(case_data)
            content_payload = json.dumps(case_data, indent=2)
        else:
            # It's a string (plain text)
            question_text = case_data
            content_payload = case_data
        
        legal_instruction = detect_legal_standard(question_text)
        system_prompt = build_system_prompt(BASE_SYSTEM_PROMPT, legal_instruction)
        
        api_key = get_openai_api_key()
        if not api_key:
            raise HTTPException(status_code=500, detail="OpenAI API Key not configured on server")

        client = OpenAI(api_key=api_key)
        
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"CASE DATA:\n{content_payload}"}
            ],
            temperature=0.1, # Very low for precision/determinism
        )
        
        return {"opinion": response.choices[0].message.content}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Humanizer ---
@app.post("/api/humanize", response_model=HumanizeRes)
def humanize_endpoint(req: HumanizeReq, stream: bool = True, current_user=Depends(get_current_user)):
    """Streams one JSON object per line. With ?stream=false it answers once, at the end."""
    if not stream:
        try:
            return run_humanize(req)
        except UnsupportedText as e:
            raise HTTPException(status_code=422, detail=str(e))
        except LLMError as e:
            raise HTTPException(status_code=502, detail=str(e))

    def lines() -> Iterator[str]:
        # The status code is already sent by now, so failures travel as an event.
        try:
            for event in humanize_events(req):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except (UnsupportedText, LLMError) as e:
            yield json.dumps({"type": "error", "message": str(e)}) + "\n"
        except Exception as e:
            print(f"Error in /api/humanize: {e!r}")
            yield json.dumps({"type": "error", "message": "Something went wrong. Your text was not changed."}) + "\n"

    return StreamingResponse(
        lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


# --- Detector ---
@app.post("/api/detect")
def detect_endpoint(req: DetectRequest, current_user=Depends(get_current_user)):
    return analyze_text(req.text)
