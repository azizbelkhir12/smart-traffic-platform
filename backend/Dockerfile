FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg

WORKDIR /app/backend

# System dependencies
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    libspatialindex-dev \
    libxrender1 \
    libxext6 \
    libx11-6 \
    libxft2 \
    libfontconfig1 \
    libfreetype6 \
    libatomic1 \
    && rm -rf /var/lib/apt/lists/*
    
# Python dependencies
COPY requirements.txt .

# CPU-compatible PyTorch
RUN python -m pip install \
    torch==2.11.0 \
    torchvision==0.26.0 \
    --index-url https://download.pytorch.org/whl/cpu

# SUMO
RUN python -m pip install eclipse-sumo==1.28.0

# Application dependencies
RUN python -m pip install -r requirements.txt

# Application source
COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"]