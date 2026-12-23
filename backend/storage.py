import hashlib, os, shutil, tempfile
from pathlib import Path
from .service import check, root


class Volume:
    def path(self, key):
        check(key and Path(key).name == key and key not in (".", ".."))
        path = root / key
        check(not path.is_symlink())
        return path

    def verify(self, blob):
        path = self.path(blob["id"])
        check(path.is_file(), "missing_file", 409)
        with path.open("rb") as stream:
            check(
                os.fstat(stream.fileno()).st_size == blob["size"]
                and hashlib.file_digest(stream, "sha256").hexdigest() == blob["sha256"],
                "integrity",
                409,
            )
        return path

    def copy(self, blob, sink):
        with self.verify(blob).open("rb") as stream:
            shutil.copyfileobj(stream, sink, 1024 * 1024)

    def temporary(self):
        return tempfile.NamedTemporaryFile(dir=root, prefix="pending-", delete=False)

    def publish(self, temp, key):
        os.replace(temp, self.path(key))


store = Volume()
