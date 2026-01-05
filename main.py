import os
import json
from typing import List, Dict
import pypdf
from anthropic import Anthropic
from tavily import TavilyClient
from dotenv import load_dotenv

# --- CONFIGURACIÓN ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

# Configuración de rutas y archivos
RAG_FOLDER = "rag_briefing"  # Nombre de la carpeta donde están los PDFs

# Archivo que contiene las instrucciones maestras
SYSTEM_PROMPT_FILE = "SystemPrompt Vars Client Generator.pdf"

# Archivos que contienen el conocimiento/contexto del negocio
CONTEXT_FILES = [
    "Diseno_y_desarrollo_web.pdf", 
    "SEO.pdf", 
    "Testimonios.pdf"
]

client_claude = Anthropic(api_key=ANTHROPIC_API_KEY)
client_tavily = TavilyClient(api_key=TAVILY_API_KEY)

def read_single_pdf(filename: str) -> str:
    """Lee un solo PDF desde la carpeta configurada y devuelve el texto limpio."""
    file_path = os.path.join(RAG_FOLDER, filename)
    text = ""
    try:
        print(f"📄 Leyendo archivo: {filename}...")
        reader = pypdf.PdfReader(file_path)
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text
    except FileNotFoundError:
        print(f"❌ ERROR: No se encontró el archivo '{filename}' en la carpeta '{RAG_FOLDER}'.")
        return ""
    except Exception as e:
        print(f"❌ ERROR leyendo '{filename}': {e}")
        return ""

def load_knowledge_base() -> str:
    """Carga y combina todos los PDFs de contexto (Servicios, Testimonios, etc)."""
    combined_text = ""
    print("📂 Cargando Base de Conocimiento (Contexto)...")
    
    for pdf_file in CONTEXT_FILES:
        content = read_single_pdf(pdf_file)
        if content:
            combined_text += f"\n--- CONTENIDO DEL DOCUMENTO: {pdf_file} ---\n{content}\n"
            
    return combined_text

def get_search_profile(keyword: str) -> Dict:
    """
    PASO 1: AGENTE DEDUCTIVO
    Analiza la keyword del servicio y deduce el sujeto/target.
    """
    print(f"🤔 Deduciendo perfil psicológico para: '{keyword}'...")
    
    prompt_deduccion = f"""
    Analiza la siguiente palabra clave de un servicio/producto: "{keyword}".
    
    Tu objetivo es identificar QUIÉN es el cliente ideal (el ser humano detrás) y qué busca, para poder investigarlo antropológicamente.
    
    Genera un objeto JSON con 5 queries de búsqueda para Google/Bing que nos permitan entender su psicología.
    
    REGLAS PARA LAS QUERIES:
    1. No busques sobre el servicio (ej. no busques "qué es seo").
    2. Busca sobre los PROBLEMAS y VIDA del cliente ideal.
    3. Si la keyword es "seo para dentistas", el sujeto es "dentistas" o "dueños clínicas dentales".
    4. Usa términos como "foro", "quejas", "pesadilla", "consejos", "rentabilidad" para hallar contenido real.
    
    Estructura JSON requerida:
    {{
        "target_detected": "Nombre del perfil detectado (ej: Dueño de constructora)",
        "queries": [
            "query 1: sobre su día a día y estrés laboral",
            "query 2: sobre sus miedos económicos o de quiebra",
            "query 3: sobre problemas específicos que tu servicio resuelve (pero desde su dolor)",
            "query 4: obsesiones o deseos de estatus/éxito",
            "query 5: objeciones comunes a contratar este tipo de servicios"
        ]
    }}
    
    Responde SOLO con el JSON.
    """

    response = client_claude.messages.create(
        model="claude-3-7-sonnet-20250219",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt_deduccion}]
    )
    
    content = response.content[0].text
    try:
        json_str = content[content.find('{'):content.rfind('}')+1]
        return json.loads(json_str)
    except:
        print("⚠️ Error parseando JSON del agente deductivo. Usando fallback.")
        return {"target_detected": keyword, "queries": [f"problemas y frustraciones {keyword}"]}

def search_web_smart(search_profile: Dict) -> str:
    """
    PASO 2 y 3: INVESTIGACIÓN
    """
    target = search_profile['target_detected']
    queries = search_profile['queries']
    
    print(f"🎯 Target Detectado: {target}")
    print(f"🌐 Iniciando investigación antropológica profunda...")
    
    compiled_results = f"PERFIL ANALIZADO: {target}\n"
    
    for q in queries:
        print(f"   🔍 Buscando: {q}")
        try:
            response = client_tavily.search(query=q, search_depth="advanced", max_results=2)
            for result in response['results']:
                compiled_results += f"\n--- Info sobre '{q}' ---\nFuente: {result['title']}\nTexto: {result['content']}\n"
        except Exception as e:
            print(f"   ⚠️ Error en búsqueda: {e}")

    return compiled_results

def generate_final_briefing(user_keyword: str):
    """Orquestador Principal"""
    
    # 1. Cargar el System Prompt desde el PDF
    print("⚙️  Cargando instrucciones del Sistema (SystemPrompt PDF)...")
    system_instruction_text = read_single_pdf(SYSTEM_PROMPT_FILE)
    
    if not system_instruction_text:
        print("⛔ DETIENDO: No se pudo cargar el System Prompt.")
        return

    # 2. Cargar el contexto (Los otros PDFs)
    pdf_context = load_knowledge_base()
    
    # 3. Deducir Queries Correctas
    search_profile = get_search_profile(user_keyword)
    
    # 4. Investigar en la Web
    web_evidence = search_web_smart(search_profile)
    
    # 5. Construir el Prompt Final
    final_prompt = f"""
    {system_instruction_text}

    =========================================
    INFORMACIÓN DE CONTEXTO (MIS SERVICIOS):
    =========================================
    {pdf_context}

    =========================================
    INVESTIGACIÓN ANTROPOLÓGICA (WEB REAL):
    =========================================
    He investigado al público objetivo basándome en la keyword "{user_keyword}". 
    Aquí tienes los datos reales sobre sus miedos, foros, discusiones y deseos:
    
    {web_evidence}

    =========================================
    INPUT DEL USUARIO:
    =========================================
    Palabra clave principal: "{user_keyword}"
    
    Genera el output con las variables solicitadas y solamente el json en cuestión.
    """

    print("🧠 Redactando el briefing final (Claude 3.7 Sonnet)...")
    
    # Llamada al modelo
    message = client_claude.messages.create(
        model="claude-3-7-sonnet-20250219",
        max_tokens=4000,
        temperature=0.7, # Creatividad controlada para el perfil psicológico
        messages=[
            {"role": "user", "content": final_prompt}
        ]
    )

    print("\n" + "="*50)
    print("RESULTADO FINAL:")
    print("="*50)
    print(message.content[0].text)
    print("="*50)

# --- EJECUCIÓN ---
if __name__ == "__main__":
    # Verificación rápida de carpeta
    if not os.path.exists(RAG_FOLDER):
        print(f"❌ ERROR: Debes crear la carpeta '{RAG_FOLDER}' y poner los PDFs dentro.")
    else:
        # Prueba
        kw = "auditoria seo prestashop"
        if kw:
            generate_final_briefing(kw)