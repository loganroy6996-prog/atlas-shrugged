# Literary Library

A static reading site with a searchable library, chapter navigation, reading progress, and book-specific themes.

## Run locally

```bash
python3 -m http.server 8080
```

Open <http://localhost:8080>.

## Build the deployable site

```bash
./scripts/build_site.sh
python3 -m http.server 8080 --directory _site
```

The build creates `_site/` with the library, reader, book text, and required artwork.

## Publish with GitHub Pages

The workflow in `.github/workflows/deploy.yml` builds and deploys the site when `main` or `master` receives a push. In repository settings, choose **Settings → Pages → Build and deployment → GitHub Actions**.

## Project structure

```text
index.html                 # Library home
catalog.json               # Books shown in the library
css/                       # Library styles
assets/                    # Favicon and book covers
shared/                    # Shared reader app and styles
books/<slug>/              # Book page, theme, text, and artwork
scripts/build_site.sh      # Builds the static deployment folder
.github/workflows/         # GitHub Pages deployment
```
