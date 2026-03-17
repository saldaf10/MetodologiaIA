import streamlit as st
import docx
import os
from groq import Groq
from dotenv import load_dotenv
import io

load_dotenv()

# Set page config
st.set_page_config(page_title="Tau Analyzer", layout="wide")

# API Key fetching
groq_api_key = os.environ.get("GROQ_API_KEY")

st.title("Sistema de Análisis de Taus")

if "ai_answers" not in st.session_state:
    st.session_state.ai_answers = {}

def extract_questions_and_options(file):
    doc = docx.Document(file)
    questions = []
    full_text_lines = []
    
    current_q = None
    q_index = 1
    
    for para in doc.paragraphs:
        full_text_lines.append(para.text)
        if not para.style:
            continue
            
        style_name = para.style.name.lower()
        
        # Identify questions by their style
        if "pregunta" in style_name:
            if current_q:
                questions.append(current_q)
            current_q = {
                "id": q_index,
                "text": para.text.strip(),
                "options": []
            }
            q_index += 1
        # Identify options
        elif "opciones" in style_name and current_q:
            current_q["options"].append(para.text.strip())
            
    if current_q:
        questions.append(current_q)
        
    full_text = "\n".join(full_text_lines)
    return questions, full_text

def ask_groq(prompt, api_key, context_text=""):
    if not api_key:
        return "Error: API key for Groq is not configured."
    client = Groq(api_key=api_key)
    
    system_msg = "Eres un experto en lectura crítica. Tu tarea es responder a esta pregunta guiándote ESTRICTAMENTE por la historia, los argumentos y el sentido propuesto EXCLUSIVAMENTE dentro del texto (TAU) adjunto. No utilices tu conocimiento externo general, debes interpretar el texto que se te da en orden."
    user_msg = f"TEXTO DEL TAU:\n\n{context_text}\n\n---\n\nBasándote únicamente en el texto proporcionado, {prompt}"
    
    try:
        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg}
            ],
            temperature=0.1,
        )
        return completion.choices[0].message.content
    except Exception as e:
        return f"Error: {str(e)}"

def compare_answers(human_text, ai_text, question_text, api_key):
    if not api_key:
        return "Error: API key for Groq is not configured."
    client = Groq(api_key=api_key)
    prompt = f"""
Pregunta original: {question_text}

Respuesta Humano: {human_text}
Respuesta IA: {ai_text}

Compara ambas respuestas. Ignora discrepancias menores como tildes, mayúsculas, o uso de sinónimos. 
Indica únicamente si hay discrepancias importantes en el sentido o concepto de la respuesta y analízalas brevemente.
"""
    try:
        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "Eres un profesor que evalúa la diferencia entre dos respuestas. Sé directo y claro."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,
        )
        return completion.choices[0].message.content
    except Exception as e:
        return f"Error: {str(e)}"

def create_answers_file(answers_dict):
    content = "Respuestas generadas por IA:\n\n"
    for q_id, data in answers_dict.items():
        content += f"Pregunta {q_id}: {data['question']}\n"
        content += f"Respuesta IA: {data['answer']}\n\n"
    return content

tab1, tab2 = st.tabs(["1. Procesar Tau y Generar Respuestas IA", "2. Comparar con Respuestas Humanas"])

with tab1:
    st.header("Subir Tau (.docx)")
    tau_file = st.file_uploader("Sube el documento Tau", type=['docx'], key="tau_uploader")
    
    if tau_file:
        st.success("Documento cargado")
        questions, full_text = extract_questions_and_options(tau_file)
        
        if not questions:
            st.warning("No se encontraron preguntas con el estilo especial en el documento.")
        else:
            st.info(f"Se encontraron {len(questions)} preguntas.")
            
            with st.expander("Ver preguntas extraídas"):
                for q in questions:
                    st.markdown(f"**Pregunta {q['id']}:** {q['text']}")
                    for i, opt in enumerate(q['options']):
                        st.markdown(f"  - {chr(97+i)}) {opt}")
                        
            st.subheader("Generar Respuestas de la IA")
            input_key = st.text_input("Ingresa tu Groq API Key (opcional si está en .env):", type="password", value=groq_api_key or "")
                
            if st.button("Generar Respuestas para todas las preguntas"):
                if not input_key:
                    st.error("Por favor proporciona una API Key de Groq.")
                else:
                    with st.spinner("Generando respuestas, esto tomará un momento..."):
                        st.session_state.ai_answers = {}
                        progress_bar = st.progress(0)
                        for idx, q in enumerate(questions):
                            prompt = f"Responde la siguiente pregunta de selección múltiple (si aplica) o abierta con una sola respuesta clara.\nPregunta: {q['text']}\n"
                            if q['options']:
                                prompt += "Opciones:\n"
                                for i, opt in enumerate(q['options']):
                                    prompt += f"{chr(97+i)}) {opt}\n"
                            
                            answer = ask_groq(prompt, input_key, context_text=full_text)
                            st.session_state.ai_answers[q['id']] = {
                                "question": q['text'],
                                "answer": answer
                            }
                            progress_bar.progress((idx + 1) / len(questions))
                        
                        st.success("Respuestas generadas exitosamente!")
                        
            if st.session_state.ai_answers:
                file_content = create_answers_file(st.session_state.ai_answers)
                st.download_button(
                    label="Descargar Respuestas de la IA",
                    data=file_content,
                    file_name="respuestas_ia.txt",
                    mime="text/plain"
                )
                with st.expander("Ver Respuestas Generadas"):
                    for q_id, data in st.session_state.ai_answers.items():
                        st.markdown(f"**Pregunta {q_id}:** {data['question']}")
                        st.markdown(f"**IA:** {data['answer']}")
                        st.markdown("---")

with tab2:
    st.header("Comparación Humano vs IA")
    if not st.session_state.ai_answers:
        st.warning("Primero debes procesar un Tau y generar las respuestas de la IA en la pestaña anterior.")
    else:
        st.write("Sube el archivo con las respuestas del humano. Puede ser un archivo .txt con las respuestas numeradas o escríbelas directamente.")
        
        input_key_comp = st.text_input("Ingresa tu Groq API Key para comparar (opcional si está en .env):", type="password", value=groq_api_key or "")
        human_text_input = st.text_area("Respuestas humanas (Escribe el número de la pregunta seguido de la respuesta, una por línea o párrafo):", height=200)
        
        if st.button("Comparar Respuestas"):
            if not input_key_comp:
                st.error("Por favor proporciona una API Key de Groq.")
            elif not human_text_input.strip():
                st.error("Por favor proporciona las respuestas humanas para comparar.")
            else:
                with st.spinner("Analizando discrepancias..."):
                    # Basic parser for human text (looking for numbers)
                    import re
                    # Simple heuristic: split by lines, look for number at the start
                    lines = human_text_input.split('\n')
                    human_answers = {}
                    current_num = None
                    current_ans = []
                    
                    for line in lines:
                        if not line.strip(): continue
                        match = re.match(r'^(\d+)[.-:)]?\s*(.*)', line.strip())
                        if match:
                            if current_num:
                                human_answers[current_num] = " ".join(current_ans)
                            current_num = int(match.group(1))
                            current_ans = [match.group(2)]
                        else:
                            if current_num:
                                current_ans.append(line.strip())
                                
                    if current_num:
                        human_answers[current_num] = " ".join(current_ans)
                        
                    for q_id, ai_data in st.session_state.ai_answers.items():
                        st.subheader(f"Pregunta {q_id}")
                        st.write(f"**Texto:** {ai_data['question']}")
                        
                        ai_ans = ai_data['answer']
                        st.write(f"**Respuesta IA:** {ai_ans}")
                        
                        hum_ans = human_answers.get(q_id, "No se proporcionó respuesta")
                        st.write(f"**Respuesta Humano:** {hum_ans}")
                        
                        if hum_ans != "No se proporcionó respuesta":
                            comparison = compare_answers(hum_ans, ai_ans, ai_data['question'], input_key_comp)
                            st.info(f"**Análisis de Discrepancias:**\n{comparison}")
                        st.markdown("---")
