"""Descriptive keywords from what is visible in a picture, on this computer only.

SigLIP base (Google, Apache-2.0), in the ONNX export by Xenova, run by ONNX Runtime on the
graphics card when there is one. Each picture becomes a 768-number fingerprint of what it shows;
each keyword is a few English descriptions turned into the same kind of fingerprint; a keyword
is proposed when SigLIP's own probability for it passes that keyword's threshold, set on a
labelled calibration set (tests/data/coco_tags.json, calibration half).

Keywords are stored in English and written in the interface language (Cat -> Chat -> Kat).
The fingerprints also let you search the library in plain words."""
import math
from pathlib import Path
import numpy as np
from PIL import Image
from . import tools
from .i18n import N_

LOGIT_SCALE = math.exp(4.7649970054626465)      # SigLIP base patch16-224's own scale and bias,
LOGIT_BIAS = -12.9324369430542                  # read from the model's weights
SEQ = 64
MEASURED_THRESHOLD = 0.001    # set on the calibration half of tests/data/coco_tags.json (precision 0.87 there)
STRICT_THRESHOLD = 0.005      # for keywords the labelled set cannot measure (beer, concert...): more cautious

# keyword (English, translated when written): (descriptions, threshold)
TAGS = {
    N_("Cat"): (["a photo of a cat"], MEASURED_THRESHOLD),
    N_("Dog"): (["a photo of a dog"], MEASURED_THRESHOLD),
    N_("Animals"): (["a photo of an animal", "a photo of animals", "a photo of a bird", "a photo of a horse",
                     "a photo of cows", "a photo of an elephant", "a photo of a giraffe", "a photo of a zebra"], MEASURED_THRESHOLD),
    N_("Computer"): (["a photo of a computer", "a photo of a laptop", "a photo of a keyboard"], MEASURED_THRESHOLD),
    N_("Plane"): (["a photo of an airplane", "a photo taken from a plane window"], MEASURED_THRESHOLD),
    N_("Boat"): (["a photo of a boat"], MEASURED_THRESHOLD),
    N_("Food"): (["a photo of food", "a photo of a meal", "a photo of a dish on a table"], MEASURED_THRESHOLD),
    N_("Bicycle"): (["a photo of a bicycle"], MEASURED_THRESHOLD),
    N_("Wine"): (["a photo of a glass of wine", "a photo of wine glasses"], MEASURED_THRESHOLD),
    N_("Beer"): (["a photo of a glass of beer", "a close-up photo of a beer"], STRICT_THRESHOLD),
    N_("Beach"): (["a photo of a beach"], MEASURED_THRESHOLD),
    N_("Sea"): (["a photo of the sea", "a photo of the ocean"], MEASURED_THRESHOLD),
    N_("Snow"): (["a photo of snow", "a photo of a snowy landscape", "a photo of skiing"], MEASURED_THRESHOLD),
    N_("Mountains"): (["a photo of mountains"], STRICT_THRESHOLD),
    N_("Concert"): (["a photo of a concert", "a photo of a band playing on stage"], STRICT_THRESHOLD),
    N_("Festival"): (["a photo of a music festival crowd", "a photo of a festival"], STRICT_THRESHOLD),
    N_("Sports event"): (["a photo of a sports match in a stadium", "a photo of a race", "a photo of a sports event"], STRICT_THRESHOLD),
    N_("Party"): (["a photo of people at a party"], STRICT_THRESHOLD),
    N_("Sunset"): (["a photo of a sunset"], STRICT_THRESHOLD),
    N_("Flowers"): (["a photo of flowers"], STRICT_THRESHOLD),
    N_("Document"): (["a photo of a document", "a photo of a receipt", "a photo of a page of text"], STRICT_THRESHOLD),
}
# keywords measured on the labelled set; the others are proposed with a stricter threshold
MEASURED = {"Cat", "Dog", "Animals", "Computer", "Plane", "Boat", "Food", "Bicycle", "Wine", "Beach", "Sea", "Snow"}
EVENT_TRAVEL = N_("Travel")                      # set from sorting: an album away from home


def folder():
    return tools.vendor("tags")


class Tagger:
    def __init__(self):
        import onnxruntime as ort
        try:
            ort.preload_dlls()
        except Exception:
            pass
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        d = folder()
        self.vision = ort.InferenceSession(str(d / "vision_model_fp16.onnx"), opts, providers=providers)
        self.text = ort.InferenceSession(str(d / "text_model_fp16.onnx"), opts, providers=providers)
        self.gpu = "CUDAExecutionProvider" in self.vision.get_providers()
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self._labels = None

    # --- fingerprints
    def image_vectors(self, paths, batch=16):
        """One normalised 768-number vector per picture (None for a picture that cannot be read)."""
        out = []
        for k in range(0, len(paths), batch):
            arrs, keep = [], []
            for p in paths[k:k + batch]:
                try:
                    with Image.open(p) as im:
                        im.draft("RGB", (448, 448))
                        im = im.convert("RGB").resize((224, 224), Image.BICUBIC)
                    a = (np.asarray(im, np.float32) / 255.0 - 0.5) / 0.5
                    arrs.append(a.transpose(2, 0, 1))
                    keep.append(True)
                except Exception:
                    keep.append(False)
            vecs = iter(self._norm(self.vision.run(["pooler_output"], {"pixel_values": np.stack(arrs)})[0])) if arrs else iter(())
            out += [next(vecs) if ok else None for ok in keep]
        return out

    def text_vectors(self, texts):
        ids = []
        for t in texts:
            e = self.tok.encode(t.lower()).ids[:SEQ]
            ids.append(e + [1] * (SEQ - len(e)))           # padded with </s>, as SigLIP was trained
        return self._norm(self.text.run(["pooler_output"], {"input_ids": np.asarray(ids, np.int64)})[0])

    @staticmethod
    def _norm(v):
        v = np.asarray(v, np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    @staticmethod
    def probability(image_vecs, text_vecs):
        return 1 / (1 + np.exp(-(LOGIT_SCALE * (np.asarray(image_vecs) @ np.asarray(text_vecs).T) + LOGIT_BIAS)))

    # --- keywords
    def labels(self):
        if self._labels is None:
            names, idx, prompts = [], [], []
            for name, (texts, _thr) in TAGS.items():
                for t in texts:
                    names.append(name)
                    prompts.append(t)
            self._labels = (names, self.text_vectors(prompts))
        return self._labels

    def scores(self, image_vecs):
        """{keyword: probability} per picture: the best of its descriptions."""
        names, tv = self.labels()
        probs = self.probability(np.stack(image_vecs), tv)
        out = []
        for row in probs:
            best = {}
            for n, p in zip(names, row):
                best[n] = max(best.get(n, 0.0), float(p))
            out.append(best)
        return out

    def keywords(self, image_vecs, thresholds=None):
        """English keywords for each picture, most likely first."""
        th = thresholds or {k: t for k, (_x, t) in TAGS.items()}
        return [[k for k, p in sorted(s.items(), key=lambda kv: -kv[1]) if p >= th[k]] for s in self.scores(image_vecs)]

    def search(self, query, image_vecs, min_probability=0.01):
        """Order of pictures matching words like "cat on a sofa", best first: [(index, probability)]."""
        tv = self.text_vectors([query if query.lower().startswith("a photo") else f"a photo of {query}"])
        p = self.probability(np.stack(image_vecs), tv)[:, 0]
        order = np.argsort(-p)
        return [(int(i), float(p[i])) for i in order if p[i] >= min_probability]
