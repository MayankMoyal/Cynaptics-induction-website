# Integrity review

The raw ZIP SHA-256 identifies exact archives. Normalized file hashes are sorted by NFC path and used to derive a namespace UUID. Text normalization removes a BOM, normalizes newlines and trailing spaces, and canonicalizes requirement order and package case. Manifest descriptions are excluded. The Python fingerprint hashes sorted AST dumps without docstrings or locations. Optional identifier normalization is heuristic. Weight hashes are sorted independently of names.

The CPU-only fingerprint image attempts restricted PyTorch loading, safetensors, ONNX initializers and HDF5/Keras weights. It hashes tensors sorted by shape and float16 content. Unsupported weights produce no tensor UUID. Code similarity uses 25-token grams, a 40-gram winnowing window and Jaccard overlap after removing baseline grams. Prediction vectors are uint8. A wrong-answer match means the same wrong class on an image where at least one prediction was wrong.

Cross-user UUID matches are HIGH and normally hold both entries. Jaccard from 0.60 is LOW, from 0.85 is MEDIUM. Agreement at least 0.995 and wrong agreement at least 0.90 is MEDIUM. A flag is a review cue. Examine the timeline and context before deciding. Baseline code and raw weights are exempt. Same-user normalized duplicates are rejected before charging quota.

The maintenance worker keeps available HIGH and MEDIUM ZIPs in owner-only directories by case ID. Default expiration is 30 days after closing. If the first submission was already deleted before another user matched it, only fingerprints and predictions remain for that earlier entry. The system cannot recreate its original source. A rescan uses the retained fingerprint and code-gram records. It does not execute student code.
