import requests, threading
_s = threading.local()
def sess():
    if not hasattr(_s, "s"):
        _s.s = requests.Session()
    return _s.s
class HTTPRange:
    def __init__(self): self.sizes = {}; self.nbytes = 0
    def size(self, path):
        if path not in self.sizes:
            self.sizes[path] = int(sess().head(path, timeout=120).headers["Content-Length"])
        return self.sizes[path]
    def cat_file(self, path, start=None, end=None, **kw):
        h = {}
        if start is not None or end is not None:
            s = 0 if start is None else start
            if s < 0: s += self.size(path)
            e = "" if end is None else str((end if end >= 0 else self.size(path) + end) - 1)
            h["Range"] = f"bytes={s}-{e}"
        for i in range(6):
            try:
                r = sess().get(path, headers=h, timeout=180)
                r.raise_for_status()
                self.nbytes += len(r.content)
                return r.content
            except Exception as ex:
                last = ex
        raise last
