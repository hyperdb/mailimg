# mailimg

Download images referenced by HTTP(S) `<img src="...">` links in `.eml` files.
The tool scans the target directory recursively. CID images, `data:` URLs,
`srcset`, and regular attachments are not downloaded.

## Run from source

Requires Python 3.10 or later. No dependencies are needed for normal use.

```powershell
python mailimg.py --target "C:\path\to\emails" --output "C:\path\to\images"
```

The original filename from each image URL is used. If a filename already exists
or another URL uses the same filename, a numeric suffix is added rather than
overwriting the file. Repeated occurrences of the same URL are downloaded once.
Use `--skip` to skip an image when its original filename already exists instead
of creating a numbered filename:

```powershell
python mailimg.py --target "C:\path\to\emails" --output "C:\path\to\images" --skip
```

The process exits with a non-zero status if any email or image fails to process.

## Build a standalone Windows executable

Install the optional packaging dependency and build a single-file executable:

```powershell
python -m pip install ".[exe]"
pyinstaller --onefile --name mailimg mailimg.py
```

The executable is created at `dist\mailimg.exe`:

```powershell
.\dist\mailimg.exe --target "C:\path\to\emails" --output "C:\path\to\images"
```

## Run tests

```powershell
python -m unittest discover -s tests -v
```
