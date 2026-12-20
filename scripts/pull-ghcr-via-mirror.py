#!/usr/bin/env python3
"""Download the ghcr dev image through a mirror on the host, chunked + resumable, then pack a docker-load tar."""
import gzip, hashlib, io, json, os, shutil, tarfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

MIRROR = "https://ghcr.dockerproxy.net/v2/p-adamiec/free-games-claimer-remaster"
TAG = "dev"
OUT = "/tmp/fgc_img"
TAR = "/tmp/fgc-v119-arm64.tar"
CHUNK = 8 << 20
WORKERS = 8
H = {"Accept": "application/vnd.oci.image.index.v1+json,"
              "application/vnd.docker.distribution.manifest.list.v2+json,"
              "application/vnd.oci.image.manifest.v1+json,"
              "application/vnd.docker.distribution.manifest.v2+json"}


def fetch(url, headers=None, timeout=90, retries=6):
    h = dict(H)
    h.update(headers or {})
    last = None
    for i in range(retries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise last


def blob_path(digest):
    return os.path.join(OUT, "blobs", digest.split(":", 1)[1])


def get_chunk(digest, start, end, dest):
    """Download bytes [start, end] into dest, resuming what is already there."""
    want = end - start + 1
    have = os.path.getsize(dest) if os.path.exists(dest) else 0
    if have == want:
        return dest
    if have > want:  # stale
        os.remove(dest)
        have = 0
    for attempt in range(8):
        try:
            r = fetch(f"{MIRROR}/blobs/{digest}", {"Range": f"bytes={start+have}-{end}"}, timeout=120)
            if r.status != 206:  # this mirror ignored Range and sent the whole blob
                raise RuntimeError(f"mirror ignored Range (status {r.status})")
            with open(dest, "ab") as f:
                while True:
                    c = r.read(1 << 20)
                    if not c:
                        break
                    f.write(c)
                    have += len(c)
            if have == want:
                return dest
            raise IOError(f"short {have}/{want}")
        except Exception as e:  # noqa: BLE001
            print(f"  chunk retry {start}-{end} have={have}/{want}: {type(e).__name__} {str(e)[:50]}", flush=True)
            have = os.path.getsize(dest) if os.path.exists(dest) else 0
            time.sleep(2)
    raise RuntimeError(f"chunk failed {digest} {start}-{end}")


def supports_range(digest):
    """True when the mirror honours Range (206). ghcr.dockerproxy.net stopped doing so (200) — fall back to whole-blob."""
    try:
        r = fetch(f"{MIRROR}/blobs/{digest}", {"Range": "bytes=0-0"}, timeout=60)
        return r.status == 206
    except Exception:  # noqa: BLE001
        return False


def download_whole(digest, size):
    dest = blob_path(digest)
    if os.path.exists(dest) and os.path.getsize(dest) == size:
        return dest
    tmp = dest + ".part"
    r = fetch(f"{MIRROR}/blobs/{digest}", timeout=300)
    with open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dest)
    print(f"got {digest[:19]} {size/1e6:.1f}MB (whole)", flush=True)
    return dest


def download(digest, size):
    dest = blob_path(digest)
    if os.path.exists(dest) and os.path.getsize(dest) == size:
        print(f"cached {digest[:19]} {size/1e6:.1f}MB", flush=True)
        return dest
    if not supports_range(digest):
        print(f"mirror ignores Range for {digest[:19]}, downloading whole blob", flush=True)
        return download_whole(digest, size)
    tmpdir = dest + ".chunks"
    os.makedirs(tmpdir, exist_ok=True)
    ranges = [(s, min(s + CHUNK - 1, size - 1)) for s in range(0, size, CHUNK)]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(lambda r: get_chunk(digest, r[0], r[1], os.path.join(tmpdir, f"{r[0]}")), ranges))
    with open(dest, "wb") as out:
        for r in ranges:
            with open(os.path.join(tmpdir, str(r[0])), "rb") as f:
                shutil.copyfileobj(f, out)
    shutil.rmtree(tmpdir, ignore_errors=True)
    print(f"got {digest[:19]} {size/1e6:.1f}MB in {time.time()-t0:.0f}s", flush=True)
    return dest


def main():
    os.makedirs(os.path.join(OUT, "blobs"), exist_ok=True)
    idx = json.load(fetch(f"{MIRROR}/manifests/{TAG}"))
    arm = [m for m in idx["manifests"] if m["platform"].get("architecture") == "arm64"
           and m["platform"].get("os") == "linux"][0]
    man = json.load(fetch(f"{MIRROR}/manifests/{arm['digest']}"))
    cfg_digest = man["config"]["digest"]
    config = json.load(fetch(f"{MIRROR}/blobs/{cfg_digest}"))
    print("config:", config.get("created"),
          config.get("config", {}).get("Labels", {}).get("org.opencontainers.image.version"), flush=True)

    jobs = [(cfg_digest, man["config"]["size"])] + [(l["digest"], l["size"]) for l in man["layers"]]
    print(f"{len(jobs)} blobs, {sum(s for _, s in jobs)/1e6:.0f}MB compressed", flush=True)
    t0 = time.time()
    for d, s in sorted(jobs, key=lambda j: -j[1]):
        download(d, s)
    print(f"all blobs in {time.time()-t0:.0f}s", flush=True)

    for d, _ in jobs:
        h = hashlib.sha256()
        with open(blob_path(d), "rb") as f:
            for c in iter(lambda: f.read(1 << 22), b""):
                h.update(c)
        if "sha256:" + h.hexdigest() != d:
            raise RuntimeError(f"digest mismatch {d}")
    print("digests verified", flush=True)

    manifest = {
        "Config": "config.json",
        "RepoTags": ["ghcr.io/p-adamiec/free-games-claimer-remaster:" + TAG],
        "Layers": [f"layer{i}/layer.tar" for i in range(len(man["layers"]))],
    }
    if len(man["layers"]) != len(config["rootfs"]["diff_ids"]):
        raise RuntimeError("layer/diff_id mismatch")
    with open(os.path.join(OUT, "config.json"), "wb") as f:
        f.write(json.dumps(config).encode())

    with tarfile.open(TAR, "w") as tar:
        tar.add(os.path.join(OUT, "config.json"), arcname="config.json")
        mf = json.dumps([manifest]).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(mf)
        tar.addfile(info, io.BytesIO(mf))
        for i, layer in enumerate(man["layers"]):
            raw = f"/tmp/fgc_img/layer{i}.tar"
            # decompress byte-for-byte so the layer's diff_id still matches the image config
            with gzip.open(blob_path(layer["digest"]), "rb") as inner, open(raw, "wb") as out:
                shutil.copyfileobj(inner, out, 1 << 22)
            tar.add(raw, arcname=f"layer{i}/layer.tar")
            os.remove(raw)
            print(f"packed layer {i}", flush=True)
    print("TAR", TAR, round(os.path.getsize(TAR) / 1e9, 2), "GB", flush=True)


if __name__ == "__main__":
    main()
