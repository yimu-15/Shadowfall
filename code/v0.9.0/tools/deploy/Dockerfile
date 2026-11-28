ARG BASE_IMAGE
FROM ${BASE_IMAGE}
# Git is required by the unchanged frozen verifier. OS package versions are recorded, not claimed frozen.
RUN set -eux; sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources; \
    apt-get update; apt-get install -y --no-install-recommends git; rm -rf /var/lib/apt/lists/*
COPY requirements-linux.txt /opt/shadowfall/requirements-linux.txt
COPY wheelhouse /wheels
RUN --network=none set -eux; cd /wheels; sha256sum -c SHA256SUMS; \
    python -m pip install --no-index --find-links=/wheels --only-binary=:all: -r /opt/shadowfall/requirements-linux.txt; \
    python -m pip check; python -c 'import cv2, numpy, PIL, scipy, sklearn, fastapi, pydantic, uvicorn, httpx; import platform; assert (platform.python_version(),numpy.__version__,cv2.__version__,PIL.__version__,scipy.__version__,sklearn.__version__)==("3.11.9","2.4.6","4.14.0","12.3.0","1.17.1","1.9.1"); print("SF_CONTAINER_RUNTIME: PASS")'; \
    python -m pip freeze --all > /opt/shadowfall/pip-freeze.txt; dpkg-query -W > /opt/shadowfall/dpkg-versions.txt; rm -rf /wheels
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 HOME=/tmp
WORKDIR /app/project
EXPOSE 8765
CMD ["python", "-B", "-m", "uvicorn", "semantic_api:app", "--app-dir", "tools/research", "--host", "0.0.0.0", "--port", "8765", "--workers", "1", "--limit-concurrency", "16"]
