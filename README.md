# 🎵 EuterpIA — Generador de Situaciones de Aprendizaje de Música (3.º ESO · Madrid)

**EuterpIA** es una herramienta diseñada para profesores de Música de Secundaria. A partir de una idea, el instrumental de tu aula y (si quieres) un tema de tu libro de texto en PDF, genera automáticamente una **Situación de Aprendizaje completa**, revisada frente a la normativa vigente de la Comunidad de Madrid y lista para descargar en un único archivo `.zip`.

---

## 📦 ¿Qué te entrega exactamente el programa?

Al pulsar un botón, EuterpIA te prepara una carpeta comprimida (`.zip`) con **4 documentos listos para usar**:

1. **`01_Legal_PGA/Situacion_de_aprendizaje_completa.pdf`**
   El documento oficial para tu Programación Didáctica o PGA, con justificación, reto, competencias específicas, criterios, contenidos (terminología oficial de Madrid), medidas DUA, enriquecimiento para alumnado de Conservatorio/AACC, salvaguarda digital y secuenciación de sesiones.
2. **`02_Evaluacion/Rubrica_y_Calculadora_Notas.xlsx`**
   Un archivo de Excel con dos pestañas:
   * **Rúbrica criterial** (niveles Iniciado, En proceso, Adquirido y Avanzado).
   * **Calculadora de notas** con fórmulas reales que calculan automáticamente la nota final de 1 a 10 según el peso de cada criterio.
3. **`03_Material_Alumnado/Guia_Alumnado.docx`**
   Un documento Word editable para entregar directamente en clase con el reto, la lectura musical obligatoria, el plan de sesiones y cómo se va a evaluar el trabajo.
4. **`04_Informe_Inspector/INFORME_REVISION_PROFESOR.md`**
   Un resumen de auditoría que te indica si todo cumple la normativa y te deja **avisos prácticos de revisión humana** (por ejemplo, recordatorios sobre privacidad al grabar interpretaciones).

---

## ⚖️ Normativa que respeta automáticamente

No tienes que memorizar decretos ni códigos. EuterpIA lleva integrado un validador automático basado en el marco legal de la **Comunidad de Madrid (curso 2026-2027)**:

* **Currículo oficial:** Decreto 65/2022 (Música 3.º ESO) y RD 217/2022. Solo utiliza códigos reales de Competencias Específicas, Criterios y Contenidos.
* **Evaluación:** Orden 1712/2023 (evaluación criterial, ponderaciones que suman 100 % y diversidad de instrumentos).
* **Inclusión:** Decreto 23/2023 y Plan IncluYO (enfoque DUA en sus 3 principios, adaptaciones NEAE y enriquecimiento para alumnado de Conservatorio o Altas Capacidades).
* **Digitalización segura:** Decreto 64/2025 (cero teléfonos móviles personales del alumnado y cero deberes digitales evaluables en casa).
* **Privacidad en grabaciones:** Guía AEPD 2026 (prohibido grabar con el móvil personal del docente; solo dispositivos corporativos del centro y custodia en EducaMadrid).
* **Propiedad intelectual:** Art. 32.3 RDL 1/1996 (dominio público y licencias Creative Commons).

---

## 🤖 ¿Cómo funciona por dentro? (Sin tecnicismos)

En lugar de pedirle todo de golpe a una IA y cruzar los dedos, EuterpIA simula una reunión real de instituto en **3 pasos**:

1. **Sala de Profesores:** Crea el borrador de la Situación de Aprendizaje apoyándose en tu idea, tu instrumental y el PDF de tu libro de texto.
2. **Consejo de Inspectores:** Revisa el borrador con lupa (primero con código automático y luego con IA) para detectar cualquier código inventado o fallo legal.
3. **Consejo Escolar:** Si Inspección ha detectado algún fallo o algo inviable en el aula, lo corrige y aprueba la versión definitiva antes de fabricar los documentos.

---

## 🚀 Guía rápida para usarlo en tu ordenador (Windows)

### Requisitos previos (solo la primera vez)
1. Tener instalado **Python 3.11 o superior** (disponible en [python.org](https://www.python.org/)).
2. *(Opcional, para usar IA real)* Conseguir una clave gratuita de **Google Gemini** en [Google AI Studio](https://aistudio.google.com/). Si no tienes clave, puedes probar el programa igualmente en **Modo Demo**.

### Paso 1: Descargar e instalar
Abre una terminal (PowerShell) en la carpeta del proyecto y ejecuta estos dos comandos:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

### Paso 2: Configurar tu clave de Gemini (opcional)
1. Haz una copia del archivo `.env.example` y llámala `.env`.
2. Ábrelo con el Bloc de notas y pega tu clave donde pone `tu_clave_de_gemini_aqui`:

```dotenv
GEMINI_API_KEY=tu_clave_real_aqui
GEMINI_MODEL=gemini-2.5-flash
```

### Paso 3: Arrancar el programa
Ejecuta este comando en la terminal:

```powershell
.\.venv\Scripts\streamlit run src/interface/web_app.py
```

Se abrirá automáticamente una página web en tu navegador (`http://localhost:8501`). Desde ahí:
1. Elige en la barra izquierda **Modo Demo** (para probar sin gastar nada) o **Gemini API (IA Real)**.
2. Rellena el nombre del centro, sesiones, instrumental y el perfil del grupo (**sin poner nunca nombres reales de alumnos**).
3. Sube el PDF de un tema de tu libro de texto si quieres que la IA lo use como base.
4. Pulsa **Generar Situacion de Aprendizaje** y descarga tu `.zip`.

---

## 🛠️ Nota técnica para desarrolladores

El proyecto sigue una **Arquitectura Hexagonal (Puertos y Adaptadores)** con integración continua en GitHub Actions:

* `src/domain/`: Modelos Pydantic v2 (`sda.py`) con invariantes legales y validador determinista (`normativa_validator.py`).
* `src/application/`: Puertos (`ai_port.py`, `knowledge_port.py`, `exporter_port.py`) y orquestador multi-agente (`generar_sda.py`).
* `src/infrastructure/`: Adaptadores intercambiables (`gemini_ai_adapter.py`, `mock_ai_adapter.py`, `pdf_rag_adapter.py`, `zip_package_exporter.py`).
* `src/interface/`: Aplicación web ligera en Streamlit (`web_app.py`).
* `data/curriculos/`: Currículo oficial estructurado en JSON (`madrid_eso_3_musica_65_2022.json`).

### Comandos de desarrollo y calidad
```powershell
# Instalar herramientas de desarrollo
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Linter, comprobación de tipos y tests unitarios
.\.venv\Scripts\ruff check src tests
.\.venv\Scripts\mypy src
.\.venv\Scripts\pytest -v
```

### Despliegue con Docker
```powershell
docker build -t euterpia .
docker run -p 8501:8501 --env-file .env euterpia
```