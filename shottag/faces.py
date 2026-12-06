"""Faces, 100% on this computer. Nothing here opens a network connection.

Detection: SCRFD (det_10g.onnx), recognition: ArcFace ResNet-50 (w600k_r50.onnx), both from
InsightFace's buffalo_l pack, run by ONNX Runtime on the NVIDIA GPU (CUDA). The CPU is used
only when no CUDA GPU is usable, and the app says so.

A face is a box, five landmarks and a 512-number fingerprint (embedding). Two faces of the same
person have embeddings pointing the same way: cosine similarity above MATCH."""
import numpy as np
from PIL import Image, ImageOps
from . import tools

MATCH = 0.36            # cosine similarity: same person at or above this
DET_SIZE = 640
DET_THRESHOLD = 0.5
MIN_FACE = 24           # pixels in the original photo; smaller faces are ignored

ARCFACE_DST = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                        [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float32)


def model_dir():
    return tools.vendor("faces")


class FaceModel:
    def __init__(self, require_gpu=False):
        import onnxruntime as ort
        try:
            ort.preload_dlls()
        except Exception:
            pass
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        d = model_dir()
        self.det = ort.InferenceSession(str(d / "det_10g.onnx"), opts, providers=providers)
        self.rec = ort.InferenceSession(str(d / "w600k_r50.onnx"), opts, providers=providers)
        self.gpu = "CUDAExecutionProvider" in self.det.get_providers() and "CUDAExecutionProvider" in self.rec.get_providers()
        if require_gpu and not self.gpu:
            raise RuntimeError("No CUDA GPU available to ONNX Runtime")
        self.det_in = self.det.get_inputs()[0].name
        self.rec_in = self.rec.get_inputs()[0].name
        self._centers = {}

    # --- detection
    def _anchors(self, h, w, stride):
        key = (h, w, stride)
        if key not in self._centers:
            ys, xs = np.mgrid[:h, :w]
            c = (np.stack([xs, ys], axis=-1).astype(np.float32) * stride).reshape(-1, 2)
            self._centers[key] = np.repeat(c, 2, axis=0)     # two anchors per place
        return self._centers[key]

    def detect(self, img):
        """img: PIL RGB. Returns [(box[x1,y1,x2,y2], score, kps 5x2)] in image pixels."""
        w0, h0 = img.size
        scale = DET_SIZE / max(w0, h0)
        nw, nh = max(1, int(round(w0 * scale))), max(1, int(round(h0 * scale)))
        canvas = np.zeros((DET_SIZE, DET_SIZE, 3), dtype=np.float32)
        canvas[:nh, :nw] = np.asarray(img.resize((nw, nh), Image.BILINEAR), dtype=np.float32)
        blob = ((canvas - 127.5) / 128.0).transpose(2, 0, 1)[None]
        outs = self.det.run(None, {self.det_in: blob})
        boxes, scores, kpss = [], [], []
        for i, stride in enumerate((8, 16, 32)):
            sc = outs[i].reshape(-1)
            bb = outs[i + 3].reshape(-1, 4) * stride
            kp = outs[i + 6].reshape(-1, 10) * stride
            fh, fw = DET_SIZE // stride, DET_SIZE // stride
            ctr = self._anchors(fh, fw, stride)
            keep = np.where(sc >= DET_THRESHOLD)[0]
            if not len(keep):
                continue
            c = ctr[keep]
            b = np.stack([c[:, 0] - bb[keep, 0], c[:, 1] - bb[keep, 1], c[:, 0] + bb[keep, 2], c[:, 1] + bb[keep, 3]], 1)
            k = kp[keep].reshape(-1, 5, 2) + c[:, None, :]
            boxes.append(b), scores.append(sc[keep]), kpss.append(k)
        if not boxes:
            return []
        boxes, scores, kpss = np.concatenate(boxes) / scale, np.concatenate(scores), np.concatenate(kpss) / scale
        out = []
        for i in _nms(boxes, scores, 0.4):
            b = boxes[i]
            if min(b[2] - b[0], b[3] - b[1]) >= MIN_FACE:
                out.append((b, float(scores[i]), kpss[i]))
        return out

    # --- recognition
    def embed(self, img, faces):
        """512-number unit vectors for each detected face of img."""
        if not faces:
            return np.zeros((0, 512), np.float32)
        crops = np.stack([align(img, kps) for _b, _s, kps in faces]).astype(np.float32)
        blob = ((crops - 127.5) / 127.5).transpose(0, 3, 1, 2)
        e = self.rec.run(None, {self.rec_in: blob})[0]
        return e / np.linalg.norm(e, axis=1, keepdims=True)

    def faces_in(self, img):
        dets = self.detect(img)
        return dets, self.embed(img, dets)


def _nms(boxes, scores, thr):
    order = scores.argsort()[::-1]
    x1, y1, x2, y2 = boxes.T
    areas = (x2 - x1) * (y2 - y1)
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        ovr = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[1:][ovr <= thr]
    return keep


def similarity_transform(src, dst):
    """Umeyama: the scale, rotation and shift that best map src points onto dst."""
    n = src.shape[0]
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s, d = src - mu_s, dst - mu_d
    cov = d.T @ s / n
    u, sig, vt = np.linalg.svd(cov)
    e = np.eye(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        e[1, 1] = -1
    r = u @ e @ vt
    var = (s ** 2).sum() / n
    c = np.trace(np.diag(sig) @ e) / var
    t = mu_d - c * r @ mu_s
    m = np.zeros((2, 3), np.float32)
    m[:, :2] = c * r
    m[:, 2] = t
    return m


def align(img, kps):
    """The 112x112 face crop ArcFace expects, as a uint8 array."""
    m = similarity_transform(np.asarray(kps, np.float32), ARCFACE_DST)
    full = np.vstack([m, [0, 0, 1]])
    inv = np.linalg.inv(full)[:2]
    out = img.transform((112, 112), Image.AFFINE, tuple(inv.reshape(-1)), resample=Image.BILINEAR)
    return np.asarray(out, dtype=np.uint8)


def load_image(path, max_side=1600):
    """A photo, turned upright, in RGB, no larger than max_side (detection does not need more)."""
    with Image.open(path) as im:
        im.draft("RGB", (max_side, max_side))
        im = ImageOps.exif_transpose(im).convert("RGB")
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.BILINEAR)
    return im


def region_of(box, size):
    """MWG region (centre x, y, width, height, all 0..1) of a box in an upright image."""
    w, h = size
    x1, y1, x2, y2 = [float(v) for v in box]
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    return dict(x=(x1 + x2) / 2 / w, y=(y1 + y2) / 2 / h, w=(x2 - x1) / w, h=(y2 - y1) / h)


def to_stored(r, orientation):
    """A region measured on the upright photo, moved to the stored pixels. MWG regions do not
    depend on the EXIF Orientation tag: they describe the pixels as stored."""
    x, y, w, h = r["x"], r["y"], r["w"], r["h"]
    o = int(orientation or 1)
    x, y, w, h = {1: (x, y, w, h), 2: (1 - x, y, w, h), 3: (1 - x, 1 - y, w, h), 4: (x, 1 - y, w, h),
                  5: (y, x, h, w), 6: (y, 1 - x, h, w), 7: (1 - y, 1 - x, h, w), 8: (1 - y, x, h, w)}.get(o, (x, y, w, h))
    return dict(r, x=x, y=y, w=w, h=h)


def to_upright(r, orientation):
    """The reverse of to_stored."""
    x, y, w, h = r["x"], r["y"], r["w"], r["h"]
    o = int(orientation or 1)
    x, y, w, h = {1: (x, y, w, h), 2: (1 - x, y, w, h), 3: (1 - x, 1 - y, w, h), 4: (x, 1 - y, w, h),
                  5: (y, x, h, w), 6: (1 - y, x, h, w), 7: (1 - y, 1 - x, h, w), 8: (y, 1 - x, h, w)}.get(o, (x, y, w, h))
    return dict(r, x=x, y=y, w=w, h=h)
