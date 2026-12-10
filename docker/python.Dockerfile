FROM python:3.12-slim

RUN pip install --no-cache-dir \
      gurobipy \
      fastapi "uvicorn[standard]" pydantic \
      numpy scipy pandas openpyxl \
      matplotlib networkx python-multipart \
      streamlit

WORKDIR /app
