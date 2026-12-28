@echo off
cd /d "%~dp0"
if not exist doc.pdf (echo Save the curriculum PDF in this folder as doc.pdf & pause & exit /b 1)
ollama pull qwen3.5:2b || (echo Is Ollama installed and running? & pause & exit /b 1)
ollama pull nomic-embed-text || (pause & exit /b 1)
if not exist .venv python -m venv .venv || (echo Is Python installed? & pause & exit /b 1)
call .venv\Scripts\activate.bat
pip install -r requirements.txt || (pause & exit /b 1)
python -m streamlit run app.py
