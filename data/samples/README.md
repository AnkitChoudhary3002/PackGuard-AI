# PackGuard AI sample files

Place repository-safe demo artwork in `artwork/` and the accompanying rulebook
in `rulebooks/`. These files are intended for visitors to test the Streamlit
app without using customer packaging or sensitive data.

## Add three demo images

Add the images below after placing them in the artifact folder:

| File | Suggested scenario | Expected workflow result |
| --- | --- | --- |
| `artwork/sample-pass.jpg` | Label includes all approved product details and strongly matches its semantic rule. | `PASS` |
| `artwork/sample-review.jpg` | Label is incomplete or only partly matches a rule. | `HUMAN REVIEW` |
| `artwork/sample-fail.jpg` | Label is missing a mandatory declaration or has a semantic score below 40%. | `FAIL` |

Use descriptive `.png`, `.jpg`, `.jpeg`, or text-based `.pdf` files if you
prefer different filenames; update this table and the root README accordingly.

## How to test a sample

1. Start the app with `uv run streamlit run src/packguard/ui.py`.
2. Upload one file from `artwork/`; uploading a new artwork automatically
   clears the previous review.
3. Select **Extract text and auto-fill**, then check the extracted product
   values.
4. Enter the sample's jurisdiction and upload its matching rulebook from
   `rulebooks/`.
5. Select **Run compliance workflow** and compare the result with the table.

## Before committing samples

- Use only artwork you own or are licensed to distribute.
- Remove personal information, genuine licence numbers, customer data, and
  confidential branding.
- Keep files small enough for a source repository; use Git LFS for large
  binaries if needed.
