# Docker Build Patterns for Python/uv

General patterns for building Docker images of Python projects using uv. Suitable for any Python/uv application destined for containers or air-gapped K8s.

## Standard Dockerfile Template

```dockerfile
FROM python:3.13-bookworm

# System deps + uv + build tools (setuptools/wheel needed to build local package)
RUN pip install uv setuptools wheel

WORKDIR /app

# Single layer: copy everything, install once.
# Two-layer pattern (deps first, then source) breaks when the local package's
# build-system.requires (setuptools/wheel) aren't in the lock file — uv tries
# to download them at build time, which fails without network.
COPY pyproject.toml uv.lock ./
COPY app/ ./app/
COPY tests/ ./tests/
RUN uv sync --frozen --no-dev

# UV_NO_SYNC prevents `uv run` from trying to re-sync/re-build the local
# package on every invocation — critical for air-gapped containers where
# build-system.requires (setuptools/wheel) can't be downloaded.
ENV PYTHONUNBUFFERED=1 \
    UV_NO_SYNC=1

ENTRYPOINT ["uv", "run", "--no-sync", "<app>"]
CMD ["--help"]
```

## Common Pitfalls

### uv sync fails with setuptools/wheel
The package's `pyproject.toml` `[build-system]` requires `setuptools` and `wheel`, but these aren't runtime deps in `uv.lock`. With `--frozen`, uv can't download them. Fix: `RUN pip install uv setuptools wheel` before `uv sync --frozen`.

### Architecture mismatch (ARM64 vs x86_64)
Apple Silicon builds ARM64 by default. Use `docker buildx build --platform linux/amd64 --load .` for cross-build, or build directly on the target Linux machine. Cross-build is slow (QEMU emulation).

### DNS failures in containers
Docker's DNS proxy (127.0.0.11) can't reach external DNS on restricted networks. Fix: `docker build --network host` bypasses Docker DNS and uses host's /etc/resolv.conf.

### Colima on Chinese networks
First `colima start` downloads an Ubuntu cloud image from GitHub. On slow Chinese networks, it loops with `"waiting 5 secs for VM"` indefinitely. Workarounds: Docker Desktop (`brew install --cask docker`), build on target Linux machine, or pre-download the VM image. See `references/colima-cn-pitfalls.md`.

### Docker Desktop first-launch license lock (macOS)
Docker Desktop locks `~/Library/Group Containers/group.com.docker/` while displaying the EULA dialog. Kill Docker processes first, write `settings.json`, then relaunch. See `references/air-gapped-k8s-deploy.md`.

### .dockerignore silently blocks COPY
If `.dockerignore` excludes a directory (e.g., `tests`) but the Dockerfile does `COPY tests/ ./tests/`, COPY produces an empty directory with no error. Always compare `.dockerignore` against COPY commands before building.

### Exporting images for air-gapped environments
```bash
docker save <image>:<tag> -o <image>-image.tar
# transfer via scp or USB
docker load -i <image>-image.tar
```
