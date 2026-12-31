# Hugging Face Spaces (Docker) image for Freight Lead Engine.
# app.tar.gz is the app's code (made by deploy/huggingface/build.sh).
FROM python:3.11-slim
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PORT=7860 \
    DATA_DIR=/home/user/appdata \
    PYTHONUNBUFFERED=1
WORKDIR /home/user/app
COPY --chown=user app.tar.gz .
RUN tar xzf app.tar.gz && rm app.tar.gz && mkdir -p "$DATA_DIR"
EXPOSE 7860
CMD ["python3", "app.py"]
