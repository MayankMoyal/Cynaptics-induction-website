# Test your submission

This development kit uses red, green and blue as **demo classes**. Replace the example model and follow the competition class order when organisers publish the dataset. The 20 generated images test the interface only.

Use Python 3.12 with uv. From this directory run `uv venv`, activate the environment, then run `uv pip install PyYAML jsonschema psutil`. Run `python check_submission.py submission` or supply a zip instead. The checker installs your requirements into a fresh environment. Only check your own trusted code. Use `--reuse-env` to skip installation if all model dependencies are already installed. Run `python local_harness.py` in the model environment to write output/predictions.csv.

The checker is advisory. **Failures caused by your code use a submission.** It estimates memory from peak CPU process-tree RSS plus twice the weight size. Runtime projects sample CPU timing over TEST_IMAGE_COUNT (demo default 10000). Neither estimate measures GPU performance. A missing version match means server compatibility is unconfirmed. Parameter counts require a model attribute exposing parameters().

## Package layout

Keep manifest.yaml, requirements.txt, predictor.py and weights/ together. Optional Python helpers go in src/. The manifest must follow manifest.schema.json. Predictor(weights_dir, device) loads the model once. predict(images) receives a list of RGB PIL images in original sizes. Return one allowed label per image in input order. Do your own preprocessing. Use the supplied device, avoid network calls, and write temporary files only under /tmp on the server.

Default limits are 300 MB compressed, 1500 MB expanded, 500 MB of weights and 200 entries. Avoid nested archives, datasets, notebooks, absolute paths and symbolic links. Use only source, configuration, documentation and supported model files.

On Windows select the submission folder and choose Compress to ZIP. On macOS use Finder’s Compress command. On Linux run `zip -r submission.zip submission`. A single wrapper folder is accepted. Run the checker against the final zip. With the Cynaptics CLI you can skip the manual zip: `cynaptics validate submission` runs the quick static check and `cynaptics submit submission` packs, uploads and follows the folder.

## Fair play and FAQ

Submit your own code and trained weights. Sharing solutions, copying another model, disguising copied code or coordinating predictions can lead to review, invalidation, disqualification or a ban. The organiser baseline is allowed. The platform compares normalized content, code structure, weights, tensors and prediction patterns. A match triggers review and does not establish misconduct.

Why did my UUID stay the same? Repacking, changing line endings or editing the manifest description does not create a new submission. Your own duplicate is rejected without a quota charge. The default limit is three accepted submissions per rolling 24 hours, with one in progress at a time.
