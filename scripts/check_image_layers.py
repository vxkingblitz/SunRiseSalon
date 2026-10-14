"""Read-only scan of a docker image save archive; stdlib, no extraction."""
import json
import sys
import tarfile

markers = [b"SUNRISE_BUILD_SECRET_SENTINEL_2026", b"SUNRISE_BACKUP_SENTINEL_2026", b"SUNRISE_HOST_SENTINEL_2026"]
with tarfile.open(sys.argv[1]) as archive:
    manifests = json.load(archive.extractfile("manifest.json"))
    layers = {layer for manifest in manifests for layer in manifest["Layers"]}
    for layer in layers:
        stream = archive.extractfile(layer)
        previous = b""
        while chunk := stream.read(1024 * 1024):
            data = previous + chunk
            assert not any(marker in data for marker in markers), "Sentinel leaked into image layer"
            previous = data[-100:]
print("PASS build isolation |", len(layers), "layers contain no secret/backup/host sentinels")
