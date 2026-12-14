# Image Docker du prototype « Parking intelligent » (IASE, Groupe 10), pour Linux.
# Construite par docker-compose.yml (à la racine du dépôt) :  docker compose up --build
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PARKING_HOTE=0.0.0.0 \
    YOLO_OFFLINE=1

WORKDIR /app/Programme

# 1. torch en version processeur (sans CUDA : image bien plus légère),
#    puis les autres bibliothèques aux versions de requirements.txt.
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install torch==2.15.0 torchvision==0.29.2 --index-url "$TORCH_INDEX" \
 && grep -vE '^(torch|torchvision)==' requirements.txt > /tmp/requirements-sans-torch.txt \
 && pip install -r /tmp/requirements-sans-torch.txt \
 && pip uninstall -y opencv-python \
 && pip install --force-reinstall --no-deps opencv-python-headless==5.1.0.95
# (OpenCV « headless », sans interface graphique : aucune bibliothèque système à ajouter)

# 2. Le programme, puis les modèles (téléchargés une seule fois, à la construction)
COPY . .
RUN python outils/telecharger_modeles.py

EXPOSE 5000
CMD ["python", "app/main.py", "--sans-navigateur"]
